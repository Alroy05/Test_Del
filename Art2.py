import os
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote
from django.conf import settings
from django.db import transaction

from app.models import (
    LogUpdate,
    RequestorTeam,
    SarTemplateJsonData,
)
from app.models.ai_business_context import AiBusinessContext
from app.models.default_template_data import DefaultTemplateData
from app.models.role import Role
from app.models.sar_json_history_data import SarJsonHistoryData
from app.models.sar_template_data import SarTemplateData
from app.models.sar_template_data_history import SarTemplateDataHistory
from app.models.spipsi_response import SpiPsiResponse
from app.services import ingestion_service

INGESTION_FUNCTION_MAP = {
    "header_first_page": ingestion_service.ingest_header_first_page_json,
    "header_revision_second_page": ingestion_service.ingest_revision_history_json,
    "header_reviewer_second_page": ingestion_service.ingest_reviewer_json,
    "header_1_1": ingestion_service.ingest_header_1_1_json,
    "header_1_2": ingestion_service.ingest_header_1_2_json,
    "header_1_3": ingestion_service.ingest_header_1_3_json,
    "header_1_4": ingestion_service.ingest_header_1_4_json,
    "header_1_5": ingestion_service.ingest_header_1_5_json,
    "header_2": ingestion_service.ingest_header_2_json,
    "header_2_1": ingestion_service.ingest_header_2_1_json,
    "header_3": ingestion_service.ingest_header_3_json,
    "header_3_1": ingestion_service.ingest_header_3_1_json,
    "header_3_2": ingestion_service.ingest_header_3_2_json,
    "header_5": ingestion_service.ingest_header_5_json,
    "header_support_team": ingestion_service.ingest_support_team_json,
    "addendum_header": ingestion_service.ingest_addendum_header_json,
}

RISK_STATEMENT_PROVISIONAL = (
    "This Risk Report reflects the solution’s residual risk based on the Non-Production "
    "environment and supports issuance of a Provisional ATO. Following "
    "production deployment, a new SAR will be produced based on the Production "
    "environment and the overall residual risk may change."
)

RISK_STATEMENT_PROVISIONAL_TO_COMPLIANT = (
    "This Risk Report reflects the solution’s residual risk based on the "
    "Production environment and supports transition from Provisional ATO to "
    "Compliant status. This assessment supersedes the Non Production based assessment used "
    "for the Provisional ATO and represents the residual risk of the production "
    "deployment."
)

RISK_STATEMENT_SAAS = (
    "This Risk Report reflects the solution’s residual risk based on the "
    "Production environment and supports transition from Provisional ATO to "
    "Compliant status. This assessment supersedes the Non-Production based assessment used "
    "for the Provisional ATO and represents the residual risk of the production "
    "deployment."
)


# ---------------------------------------------------------------------------
# SAR header -> RequestorTeam propagation
# ---------------------------------------------------------------------------

VALID_OVERALL_RISKS = {"LOW", "MEDIUM", "HIGH"}


def _normalize_overall_risk(value):
    if value is None:
        return None

    risk = str(value).strip().upper()

    if not risk:
        return None

    if risk not in VALID_OVERALL_RISKS:
        raise ValueError(
            f"Invalid overall_risk '{value}'. "
            f"Expected one of: {', '.join(sorted(VALID_OVERALL_RISKS))}."
        )

    return risk


@dataclass(frozen=True)
class HeaderFieldPropagation:
    """
    Describes how one key inside a SAR header's json_data maps onto a
    RequestorTeam column.

    json_key     - key inside SarTemplateJsonData.json_data
    model_field  - attribute on RequestorTeam to update
    normalize    - turns the raw JSON value into the value stored on the
                   model (also used when comparing old vs new JSON values).
                   May raise ValueError to reject an invalid value.
    """

    json_key: str
    model_field: str
    normalize: Callable[[Any], Any] = lambda value: value


# Register new header -> RequestorTeam propagations here. Each header can
# propagate any number of keys.
HEADER_REQUEST_PROPAGATION_MAP: dict[str, list[HeaderFieldPropagation]] = {
    "header_first_page": [
        HeaderFieldPropagation(
            json_key="overall_risk",
            model_field="overall_risk",
            normalize=_normalize_overall_risk,
        ),
    ],
}


def propagate_header_changes_to_request(
    request_details,
    header_name,
    old_json_data,
    new_json_data,
) -> dict:
    """
    Copy registered header values onto the RequestorTeam row when they changed.

    A field is propagated only when its key is present in the new JSON and its
    (normalized) value differs from the previous JSON. Values that did not
    change in the header are left alone, so an unrelated save never overwrites
    a RequestorTeam value that was updated somewhere else.

    Returns {model_field: {"old": ..., "new": ...}} for every field written.
    """
    propagations = HEADER_REQUEST_PROPAGATION_MAP.get(header_name)

    if not propagations:
        return {}

    old_json_data = old_json_data if isinstance(old_json_data, dict) else {}
    new_json_data = new_json_data if isinstance(new_json_data, dict) else {}

    changed_fields = {}

    for propagation in propagations:
        if propagation.json_key not in new_json_data:
            continue

        new_value = propagation.normalize(new_json_data.get(propagation.json_key))
        try:
            old_value = propagation.normalize(old_json_data.get(propagation.json_key))
        except ValueError:
            # A bad value already stored in the old JSON must not block saving
            # a corrected one; treat it as "different" so the new value is applied.
            old_value = object()

        if new_value == old_value:
            continue

        current_value = getattr(request_details, propagation.model_field)

        if current_value == new_value:
            continue

        setattr(request_details, propagation.model_field, new_value)

        changed_fields[propagation.model_field] = {
            "old": current_value,
            "new": new_value,
        }

    if changed_fields:
        request_details.save(update_fields=[*changed_fields.keys(), "updated_on"])

    return changed_fields


def get_default_template_html(header_name: str) -> str:
    default_row = (
        DefaultTemplateData.objects.filter(header_name=header_name, is_active=2)
        .order_by("-id")
        .first()
    )

    if default_row is None or not (default_row.header_data or "").strip():
        raise ValueError(
            f"No active default template found for header_name='{header_name}'."
        )

    return default_row.header_data


def render_header_html(header_name: str, json_data: dict, request_obj) -> str:
    ingest_fn = INGESTION_FUNCTION_MAP.get(header_name)

    if ingest_fn is None:
        raise ValueError(
            f"No ingestion function registered for header_name='{header_name}'."
        )

    default_html = get_default_template_html(header_name)

    return ingest_fn(
        html_content=default_html,
        json_data=json_data or {},
        request_obj=request_obj,
    )


def get_sar_form_context(request_details, user) -> dict:

    sar_json_rows = (
        SarTemplateJsonData.objects.filter(
            request=request_details,
            is_active=1,
        )
        .order_by(
            "header_name",
            "-created_date",
        )
        .values(
            "header_name",
            "json_data",
            "section_status",
        )
    )

    sections = {}
    section_status = {}

    for row in sar_json_rows:
        header_name = row["header_name"]

        if not header_name:
            continue

        if header_name not in sections:
            sections[header_name] = row["json_data"] or {}
            section_status[header_name] = SarTemplateJsonData.STATUS_LABELS.get(
                row["section_status"], "DRAFT"
            )

    user_type = user.user_type
    current_status = request_details.status
    current_sub_status = request_details.sub_status

    data = {
        "page_title": (f"View SAR Template - {request_details.sgp_id}"),
        "solutionName": request_details.solution_name or "",
        "projectName": request_details.project_name or "",
        "atoStatus": request_details.ato_status,
        "route_to_view": False,
        "goLiveDate": (
            request_details.go_live_date.strftime("%b %Y")
            if request_details.go_live_date
            else ""
        ),
        "sgpId": request_details.sgp_id,
        "solutionType": (
            RequestorTeam.SOLUTION_TYPE_CHOICES.get(
                request_details.solution_type,
                "-",
            )
        ),
        "is_new": False,
        "sections": sections,
        "section_status": section_status,
        "comments": False,
        "isExportPdf": False,
        "save_as_draft": False,
        "send_to_sol_team": False,
        "send_to_sec_res": False,
        "send_to_leadership": False,
        "send_to_lead": False,
        "show_ato_status": False,
        "draftExportPdf": True,
        "isContentEditable": "false",
        "isContentEditableReviewer": "false",
        "isContentEditableRevision": "false",
        "securityLogComments": [],
        "sarLogComments": [],
        "revisionHistory": [],
    }

    header_3_2 = sections.get("header_3_2", {})
    data["is_new"] = (
        header_3_2.get("is_new", False) if isinstance(header_3_2, dict) else False
    )

    if (
        user_type in [Role.ROLE_TYPE_AU, Role.ROLE_TYPE_TL]
        and current_sub_status
        in [
            RequestorTeam.SUB_STATUS_SECURITY_REVIEW,
            RequestorTeam.SUB_STATUS_AI_COMPLETE,
            RequestorTeam.SUB_STATUS_AI_FAILED,
        ]
        and current_status
        not in [
            RequestorTeam.STATUS_CLEARANCE,
            RequestorTeam.STATUS_ASSESSMENT_LEAD_REVIEW,
            RequestorTeam.STATUS_CONTINUOUS_MONITORING,
        ]
    ):
        data["show_ato_status"] = True

    if current_sub_status in [
        RequestorTeam.SUB_STATUS_SOL_TEAM_REVIEW
    ] and user_type in [
        Role.ROLE_TYPE_AU,
        Role.ROLE_TYPE_RQ,
    ]:
        data["send_to_sec_res"] = True
        data["comments"] = True

    elif current_sub_status in [
        RequestorTeam.SUB_STATUS_SECURITY_REVIEW,
        RequestorTeam.SUB_STATUS_AI_COMPLETE,
        RequestorTeam.SUB_STATUS_AI_FAILED,
    ] and user_type in [
        Role.ROLE_TYPE_AU,
        Role.ROLE_TYPE_TL,
    ]:
        data["send_to_lead"] = True
        data["send_to_sol_team"] = True
        data["isContentEditable"] = "true"
        data["isContentEditableReviewer"] = "true"
        data["isContentEditableRevision"] = "true"
        data["comments"] = True
        data["save_as_draft"] = True

    if current_status in [
        RequestorTeam.STATUS_CONTINUOUS_MONITORING,
        RequestorTeam.STATUS_CLEARANCE,
        RequestorTeam.STATUS_ASSESSMENT_LEAD_REVIEW,
    ]:
        data["route_to_view"] = True

    if (
        request_details.sar_status == RequestorTeam.SAR_CREATED
        and request_details.status == RequestorTeam.STATUS_CONTINUOUS_MONITORING
    ):
        data["isExportPdf"] = True

    if request_details.status == RequestorTeam.STATUS_CONTINUOUS_MONITORING:
        data["draftExportPdf"] = False

    return data


def save_sar_form_data(
    request_details,
    data,
    user,
):
    sections = data.get("sections")
    section_status_dict = data.get("section_status")
    action = data.get("action")
    comments = data.get("comments")
    ato_status = data.get("atoStatus")

    updated_headers = []
    skipped_headers = []
    request_updates = {}

    with transaction.atomic():
        if action != "send_to_sec_res":
            for header_name, new_json_data in sections.items():
                new_json_data = new_json_data or {}

                incoming_status_label = section_status_dict.get(
                    header_name,
                    "DRAFT",
                )
                new_section_status = SarTemplateJsonData.STATUS_VALUES.get(
                    incoming_status_label, 1
                )

                existing_row = (
                    SarTemplateJsonData.objects.select_for_update()
                    .filter(
                        request=request_details,
                        header_name=header_name,
                        is_active=1,
                    )
                    .first()
                )

                json_unchanged = (
                    existing_row and existing_row.json_data == new_json_data
                )

                status_unchanged = (
                    existing_row and existing_row.section_status == new_section_status
                )

                if json_unchanged and status_unchanged:
                    skipped_headers.append(header_name)
                    continue

                needs_refresh = True

                if not json_unchanged:
                    request_updates.update(
                        propagate_header_changes_to_request(
                            request_details=request_details,
                            header_name=header_name,
                            old_json_data=(
                                existing_row.json_data if existing_row else {}
                            ),
                            new_json_data=new_json_data,
                        )
                    )

                if existing_row:
                    SarJsonHistoryData.objects.create(
                        original_id=existing_row.id,
                        header_name=existing_row.header_name,
                        json_data=existing_row.json_data,
                        request=existing_row.request,
                        created_by=existing_row.created_by,
                        original_created_date=existing_row.created_date,
                        archived_by=user,
                    )
                    existing_row.delete()

                SarTemplateJsonData.objects.create(
                    header_name=header_name,
                    json_data=new_json_data,
                    request=request_details,
                    section_status=new_section_status,
                    needs_refresh=needs_refresh,
                    created_by=user,
                    is_active=1,
                )

                updated_headers.append(header_name)

            if ato_status:
                new_ato_status = ato_status
                old_ato_status = request_details.ato_status
                if str(new_ato_status) != str(old_ato_status):
                    LogUpdate.objects.create(
                        request=request_details,
                        event=LogUpdate.ATO_STATUS_EVENT,
                        old_value=str(old_ato_status),
                        new_value=str(new_ato_status),
                        response_for="ATO Status",
                        created_by=user,
                        user_role=user.current_role,
                    )
                request_details.ato_status = ato_status
                request_details.save()

        if action != "save_as_draft" and comments:
            LogUpdate.objects.create(
                request=request_details,
                event=LogUpdate.SAR_LOG_EVENT,
                old_value="-",
                new_value=comments,
                response_for=Role.get_status_as_string_by_id(user.user_type),
                created_by=user,
                user_role=user.current_role,
            )

    return {
        "updated_headers": updated_headers,
        "skipped_headers": skipped_headers,
        "request_updates": request_updates,
    }


@transaction.atomic
def refresh_sar_html(
    request_details,
    user,
    header_names=None,
) -> dict:

    dirty_json_qs = SarTemplateJsonData.objects.select_for_update().filter(
        request=request_details,
        is_active=1,
        needs_refresh=True,
    )

    if header_names:
        dirty_json_qs = dirty_json_qs.filter(header_name__in=header_names)

    dirty_rows = {row.header_name: row for row in dirty_json_qs}

    # header_2's custom text is rendered under the diagram in header_2_1, so
    # header_2_1 is re-rendered whenever header_2 is.
    if "header_2" in dirty_rows and "header_2_1" not in dirty_rows:
        header_2_1_row = (
            SarTemplateJsonData.objects.select_for_update()
            .filter(
                request=request_details,
                is_active=1,
                header_name="header_2_1",
            )
            .first()
        )
        if header_2_1_row:
            dirty_rows["header_2_1"] = header_2_1_row

    if not dirty_rows:
        return {
            "refreshed_headers": [],
            "unmapped_headers": [],
            "failed_headers": {},
        }

    existing_html_rows = {
        row.header_name: row
        for row in SarTemplateData.objects.select_for_update().filter(
            request=request_details,
            is_active=1,
            header_name__in=dirty_rows.keys(),
        )
    }

    refreshed_headers = []
    unmapped_headers = []
    failed_headers = {}
    consumed_row_ids = []

    for header_name, json_row in dirty_rows.items():
        if header_name not in INGESTION_FUNCTION_MAP:
            unmapped_headers.append(header_name)
            continue

        existing_html_row = existing_html_rows.get(header_name)

        if header_name == "header_5":
            header_5_data = json_row.json_data or {}

            is_header_5_enabled = (
                isinstance(header_5_data, dict)
                and header_5_data.get("is_enabled") is True
            )

            if not is_header_5_enabled:
                consumed_row_ids.append(json_row.id)
                refreshed_headers.append(header_name)
                continue

        if header_name == "addendum_header":
            addendum_data = json_row.json_data or {}

            is_addendum_enabled = (
                isinstance(addendum_data, dict)
                and addendum_data.get("is_enabled") is True
            )

            if not is_addendum_enabled:
                if existing_html_row:
                    SarTemplateDataHistory.objects.create(
                        original_id=existing_html_row.id,
                        header_name=(existing_html_row.header_name),
                        header_data=(existing_html_row.header_data),
                        request_id=(existing_html_row.request_id),
                        comment=(existing_html_row.comment),
                        created_by_id=(existing_html_row.created_by_id),
                        original_created_date=(existing_html_row.created_date),
                        archived_by_id=user.id,
                    )

                    existing_html_row.delete()

                consumed_row_ids.append(json_row.id)

                refreshed_headers.append(header_name)

                continue

        try:
            rendered_html = render_header_html(
                header_name=header_name,
                json_data=json_row.json_data,
                request_obj=request_details,
            )
        except Exception as exc:
            failed_headers[header_name] = str(exc)
            continue

        if existing_html_row:
            SarTemplateDataHistory.objects.create(
                original_id=existing_html_row.id,
                header_name=existing_html_row.header_name,
                header_data=existing_html_row.header_data,
                request_id=existing_html_row.request_id,
                comment=existing_html_row.comment,
                created_by_id=existing_html_row.created_by_id,
                original_created_date=(existing_html_row.created_date),
                archived_by_id=user.id,
            )

            existing_html_row.delete()

        SarTemplateData.objects.create(
            header_name=header_name,
            header_data=rendered_html,
            request_id=request_details.sgp_id,
            created_by=user,
            is_active=1,
        )

        refreshed_headers.append(header_name)
        consumed_row_ids.append(json_row.id)

    if consumed_row_ids:
        SarTemplateJsonData.objects.filter(id__in=consumed_row_ids).update(
            needs_refresh=False
        )

    optional_section_result = ingestion_service.update_optional_section_html(
        request_details=request_details,
        user=user,
    )

    print(optional_section_result)

    return {
        "refreshed_headers": refreshed_headers,
        "unmapped_headers": unmapped_headers,
        "failed_headers": failed_headers,
    }


@transaction.atomic
def initialize_sar_html(request_details, user) -> dict:
    default_rows = DefaultTemplateData.objects.filter(is_active=2).exclude(
        header_name="addendum_header"
    )

    existing_header_names = set(
        SarTemplateData.objects.filter(
            request=request_details, is_active=1
        ).values_list("header_name", flat=True)
    )

    initialized_headers = []
    skipped_headers = []

    for default_row in default_rows:
        header_name = default_row.header_name

        if header_name in existing_header_names:
            skipped_headers.append(header_name)
            continue

        default_html = (default_row.header_data or "").strip()

        if not default_html:
            skipped_headers.append(header_name)
            continue

        SarTemplateData.objects.create(
            header_name=header_name,
            header_data=default_html,
            request_id=request_details.sgp_id,
            created_by=user,
            is_active=1,
        )

        initialized_headers.append(header_name)

    return {
        "initialized_headers": initialized_headers,
        "skipped_headers": skipped_headers,
    }


@transaction.atomic
def sync_request_derived_json_sections(request_details, user) -> dict:
    derived_header_names = [
        "header_1_1",
        "header_1_5",
        "header_2_1",
        "header_support_team",
    ]

    existing_json_by_header = {
        row.header_name: row.json_data
        for row in SarTemplateJsonData.objects.select_for_update().filter(
            request=request_details,
            is_active=1,
            header_name__in=derived_header_names,
        )
    }

    # ---------------------------------------------------------
    # header_1_1 - owns description (the risk statement) and risk_status
    # ---------------------------------------------------------
    header_1_1_fields = {
        "description": get_risk_statement(request_details),
        "risk_status": (request_details.overall_risk or "LOW").upper(),
    }

    # ---------------------------------------------------------
    # header_1_5 - owns hosting_model, hosting_details, has_details
    # ---------------------------------------------------------
    header_1_5_fields = build_header_1_5_fields(request_details)

    # ---------------------------------------------------------
    # header_2_1 - owns image_links entirely.
    # ---------------------------------------------------------

    architecture_filename = (
        SpiPsiResponse.objects.filter(
            request=request_details,
            question__qid=10,
        )
        .values_list(
            "filename",
            flat=True,
        )
        .first()
    )
    image_links = []
    if architecture_filename:
        filenames = [
            file_name.strip()
            for file_name in architecture_filename.split("||")
            if file_name.strip()
        ]
        base_path = os.path.join(
            settings.MEDIA_ROOT,
            "requestor",
            str(request_details.sgp_id),
        )
        backend_domain = settings.BACKEND_DOMAIN.rstrip("/")
        for file_name in filenames:
            full_path = os.path.join(
                base_path,
                file_name,
            )
            if not os.path.exists(full_path):
                continue
            encoded_file_name = quote(
                file_name,
                safe="()_-. ",
            ).replace(" ", "%20")
            image_links.append(
                {
                    "file_name": file_name,
                    "url": (
                        f"{backend_domain}/storage/"
                        f"serve-architecture-files/"
                        f"{request_details.sgp_id}/"
                        f"{encoded_file_name}/"
                    ),
                }
            )
    header_2_1_fields = {
        "image_links": image_links,
    }

    role_field_map = [
        (
            "Business Sponsor",
            "business_sponsor_first_name",
            "business_sponsor_last_name",
            "bussiness_sponser",
        ),
        (
            "Business Lead",
            "business_lead_first_name",
            "business_lead_last_name",
            "business_lead",
        ),
        (
            "Project Manager",
            "project_manager_first_name",
            "project_manager_last_name",
            "project_manager",
        ),
        ("Solution Architect", "its_arch_first_name", "its_arch_last_name", "its_arch"),
    ]

    contacts = [
        {
            "role": role,
            "name": f"{getattr(request_details, first_field, '') or ''} "
            f"{getattr(request_details, last_field, '') or ''}".strip(),
            "email": getattr(request_details, email_field, "") or "",
        }
        for role, first_field, last_field, email_field in role_field_map
    ]

    header_support_team_fields = {"contacts": contacts}
    fields_by_header = {
        "header_1_1": header_1_1_fields,
        "header_1_5": header_1_5_fields,
        "header_2_1": header_2_1_fields,
        "header_support_team": header_support_team_fields,
    }

    updated_headers = []
    unchanged_headers = []

    for header_name, derived_fields in fields_by_header.items():
        merged_json_data = {
            **existing_json_by_header.get(header_name, {}),
            **derived_fields,
        }

        changed = _upsert_json_section(
            request_details=request_details,
            header_name=header_name,
            new_json_data=merged_json_data,
            user=user,
        )

        (updated_headers if changed else unchanged_headers).append(header_name)

    return {
        "updated_headers": updated_headers,
        "unchanged_headers": unchanged_headers,
    }


def get_risk_statement(request_details) -> str:
    if request_details.solution_type == RequestorTeam.SOLUTION_TYPE_SAAS:
        return RISK_STATEMENT_SAAS

    if request_details.prod_onboarding_done:
        return RISK_STATEMENT_PROVISIONAL_TO_COMPLIANT

    return RISK_STATEMENT_PROVISIONAL


def build_header_1_5_fields(request_details) -> dict:
    q4 = _get_spi_psi_response(request_details, 4)
    q5_comments = _get_spi_psi_response(request_details, 5, "comments")
    default_details = q5_comments if q4 == "Other" else ""

    hosting = _get_ai_hosting_information(request_details)
    ai_model = _clean_text(hosting.get("hosting_model"))
    ai_summary = _clean_text(hosting.get("hosting_summary"))
    hosting_details = ai_summary or ("" if ai_model else default_details)

    return {
        "hosting_model": ai_model or q4,
        "hosting_details": hosting_details,
        "has_details": bool(hosting_details),
    }


def _get_ai_hosting_information(request_details) -> dict:
    row = (
        AiBusinessContext.objects.filter(
            request=request_details,
            header_name="hosting_information",
            is_active=1,
        )
        .order_by("-created_on")
        .first()
    )
    hosting = row.header_data if row else None
    return hosting if isinstance(hosting, dict) else {}


def _clean_text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _get_spi_psi_response(request_details, question_id, attr="response"):
    row = SpiPsiResponse.objects.filter(
        request=request_details, question_id=question_id
    ).first()
    return getattr(row, attr, None) or "" if row else ""


def _upsert_json_section(request_details, header_name, new_json_data, user) -> bool:
    existing_row = (
        SarTemplateJsonData.objects.select_for_update()
        .filter(request=request_details, header_name=header_name, is_active=1)
        .first()
    )

    if existing_row and existing_row.json_data == new_json_data:
        return False

    section_status = (
        existing_row.section_status
        if existing_row
        else SarTemplateJsonData.STATUS_VALUES.get("DRAFT", 1)
    )

    if existing_row:
        SarJsonHistoryData.objects.create(
            original_id=existing_row.id,
            header_name=existing_row.header_name,
            json_data=existing_row.json_data,
            request=existing_row.request,
            created_by=existing_row.created_by,
            original_created_date=existing_row.created_date,
            archived_by=user,
        )
        existing_row.delete()

    SarTemplateJsonData.objects.create(
        header_name=header_name,
        json_data=new_json_data,
        request=request_details,
        section_status=section_status,
        needs_refresh=True,
        created_by=user,
        is_active=1,
    )

    return True


from django.db import transaction

from app.models import SarTemplateJsonData


def update_sar_go_live_date_json(
    request_details,
    go_live_date,
):
    formatted_go_live_date = go_live_date.isoformat() if go_live_date else None

    changed_headers = []

    sar_json_rows = (
        SarTemplateJsonData.objects.select_for_update()
        .filter(
            request=request_details,
            is_active=1,
            header_name__in=[
                "header_first_page",
                "header_3_1",
            ],
        )
        .order_by(
            "header_name",
            "-created_date",
        )
    )

    latest_rows = {}

    for row in sar_json_rows:
        if row.header_name not in latest_rows:
            latest_rows[row.header_name] = row

    first_page_row = latest_rows.get("header_first_page")

    if first_page_row:
        first_page_data = dict(first_page_row.json_data or {})

        if first_page_data.get("go_live_date") != formatted_go_live_date:
            first_page_data["go_live_date"] = formatted_go_live_date

            first_page_row.json_data = first_page_data
            first_page_row.needs_refresh = True

            first_page_row.save(
                update_fields=[
                    "json_data",
                    "needs_refresh",
                    "updated_date",
                ]
            )

            changed_headers.append("header_first_page")
    header_3_1_row = latest_rows.get("header_3_1")

    if header_3_1_row:
        header_3_1_data = dict(header_3_1_row.json_data or {})

        events = header_3_1_data.get(
            "events",
            [],
        )

        events_changed = False
        updated_events = []

        if isinstance(events, list):
            for event in events:
                if not isinstance(event, dict):
                    updated_events.append(event)
                    continue

                updated_event = dict(event)

                if updated_event.get("test_date") != formatted_go_live_date:
                    updated_event["test_date"] = formatted_go_live_date
                    events_changed = True

                updated_events.append(updated_event)

        if events_changed:
            header_3_1_data["events"] = updated_events

            header_3_1_row.json_data = header_3_1_data
            header_3_1_row.needs_refresh = True

            header_3_1_row.save(
                update_fields=[
                    "json_data",
                    "needs_refresh",
                    "updated_date",
                ]
            )

            changed_headers.append("header_3_1")

    return changed_headers
