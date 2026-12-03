import os

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from app.services.sar_form_service import get_risk_statement
from app.constants import CONTROLS_DICT
from app.models import SarTemplateJsonData, LogUpdate, SpiPsiResponse, RequestorTeam

@transaction.atomic
def initialize_sar_sections(
    request_details,
    user,
):

    existing_rows = list(
        SarTemplateJsonData.objects.select_for_update()
        .filter(
            request=request_details,
            is_active=1,
        )
        .order_by("header_name", "-created_date")
    )

    existing_sections = {}

    for row in existing_rows:
        if row.header_name not in existing_sections:
            existing_sections[row.header_name] = row

    sections_to_create = []

    spi_psi_responses = {
        response.question_id: response
        for response in SpiPsiResponse.objects.filter(
            request=request_details,
            question_id__in=[4, 5, 10, 14, 15],
        )
    }

    def get_response(question_id, attribute="response"):
        response_obj = spi_psi_responses.get(question_id)
        if not response_obj:
            return ""
        value = getattr(response_obj, attribute, None)
        if value is None:
            return ""
        return str(value).strip()

    if "header_first_page" not in existing_sections:
        header_first_page_data = {
            "solution_name": request_details.solution_name or "",
            "version": "",
            "overall_risk": request_details.overall_risk or None,
            "go_live_date": (
                request_details.go_live_date.isoformat()
                if request_details.go_live_date
                else None
            ),
            "apm_solution_id": request_details.apm_solution_id or "",
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_first_page",
                json_data=header_first_page_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    if "header_revision_second_page" not in existing_sections:
        revision_log = (
            LogUpdate.objects.filter(
                request=request_details,
                event=LogUpdate.SAR_LOG_EVENT,
                response_for__in=[
                    "Security Resource",
                    "System Super Admin",
                ],
            )
            .order_by("created_date")
            .first()
        )

        if not revision_log:
            revision_log = (
                LogUpdate.objects.filter(
                    request=request_details,
                    event=LogUpdate.SAR_LOG_EVENT,
                )
                .order_by("created_date")
                .first()
            )

        if revision_log:
            author = revision_log.created_by_name or ""
            revision_id = revision_log.id
            revision_date = revision_log.created_date
        else:
            author = f"{user.first_name} {user.last_name}".strip()
            revision_id = None
            revision_date = timezone.now()

        header_revision_second_page_data = {
            "revisions": [
                {
                    "id": revision_id,
                    "version": "0.1",
                    "author": author,
                    "date": (
                        revision_date.isoformat()
                        if revision_date
                        else None
                    ),
                    "revision": "Initial SAR draft",
                }
            ]
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_revision_second_page",
                json_data=header_revision_second_page_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    if "header_reviewer_second_page" not in existing_sections:
        reviewers = request_details.get_assigned_security_users()
        current_date = timezone.now()

        reviewer_list = []

        for reviewer in reviewers:
            reviewer_name = (
                reviewer.get_full_name()
                if reviewer.first_name and reviewer.last_name
                else ""
            )

            reviewer_list.append(
                {
                    "id": reviewer.id,
                    "reviewer": reviewer_name,
                    "date": current_date.isoformat(),
                }
            )

        header_reviewer_second_page_data = {
            "reviewers": reviewer_list
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_reviewer_second_page",
                json_data=header_reviewer_second_page_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Solution Overview
    if "header_1" not in existing_sections:
        header_1_data = {
            "description": (
                "The Global Information Security Group's (GISG) Solution Review "
                "Service provides assessment of security risks and controls in new "
                "technology solutions to ensure minimal residual risk to KPMG, "
                "Global IT and alignment to laws, regulations and other agreements. "
                "Assessments may include reviews of architecture / technical security "
                "conformance and third party involvement in solution delivery and "
                "support.\n\n"
                "The Security Assessment Report (SAR) is the formal GISG document "
                "of a solution's compliance to KPMG International's security testing "
                "and technical security standards. This assessment report on the "
                "production use of solutions and infrastructure operated by or on "
                "behalf of KPMG International, as defined by the Global Information "
                "Security Policy."
            )
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1",
                json_data=header_1_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Risk Summary
    if "header_1_1" not in existing_sections:
        header_1_1_data = {
            "description": get_risk_statement(request_details),
            "risk_status": request_details.overall_risk or None,
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1_1",
                json_data=header_1_1_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
    )

    # Solution Summary
    if "header_1_2" not in existing_sections:
        header_1_2_data = {
            "description": "",
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1_2",
                json_data=header_1_2_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Data Classification and Business Criticality
    if "header_1_3" not in existing_sections:
        ques_14_resp = get_response(14).lower()
        ques_15_resp = get_response(15).lower()

        # Data classification values
        kpmg_public = False
        kpmg_confidential = False
        kpmg_restricted = False

        # Business criticality values
        bc0_low_impact = False
        bc1_important = False
        bc2_critical = False
        bc3_essential = False
        bc4_mission_critical = False

        # Question 15: Data Classification
        if ques_15_resp == "kpmg public":
            kpmg_public = True

        elif ques_15_resp == "kpmg confidential":
            kpmg_confidential = True

        elif ques_15_resp in [
            "kpmg restricted",
            "kpmg highly confidential",
        ]:
            kpmg_restricted = True

        # Question 14: Business Criticality
        if ques_14_resp == "bc0/1":
            bc0_low_impact = True
            bc1_important = True

        elif ques_14_resp in [
            "bc0",
            "bc0 - low impact",
        ]:
            bc0_low_impact = True

        elif ques_14_resp in [
            "bc1",
            "bc1 - important",
        ]:
            bc1_important = True

        elif ques_14_resp in [
            "bc2",
            "bc2 - critical",
        ]:
            bc2_critical = True

        elif ques_14_resp in [
            "bc3",
            "bc3 - essential",
        ]:
            bc3_essential = True

        elif ques_14_resp in [
            "bc4",
            "bc4 - mission critical system",
        ]:
            bc4_mission_critical = True

        header_1_3_data = {
            "data_classification": {
                "kpmg_public": kpmg_public,
                "kpmg_confidential": kpmg_confidential,
                "kpmg_restricted": kpmg_restricted,
            },
            "business_criticality": {
                "bc0_low_impact": bc0_low_impact,
                "bc1_important": bc1_important,
                "bc2_critical": bc2_critical,
                "bc3_essential": bc3_essential,
                "bc4_mission_critical": bc4_mission_critical,
            },
            "show_bc4": bc4_mission_critical,
            "is_editable": request_details.request_type != RequestorTeam.REQUEST_TYPE_NEW,
            "policy_url": (
                "https://kieps.kpmg.com/spgip/#/doc/f8f79305-492a-ef11-86d4-002248206d19"
            ),
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1_3",
                json_data=header_1_3_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Users
    if "header_1_4" not in existing_sections:
        header_1_4_data = {
            "internal_client_service_delivery": False,
            "internal_client_support_service": False,
            "external_third_party_vendor": False,
            "external_public": False,
            "external_client": False,
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1_4",
                json_data=header_1_4_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Hosting
    if "header_1_5" not in existing_sections:
        hosting_model = get_response(4)
        has_details = False
        hosting_details = ""

        if hosting_model.strip().lower() == "other":
            has_details = True
            hosting_details = get_response(
                question_id=5,
                attribute="comments",
            )

        header_1_5_data = {
            "hosting_model": hosting_model,
            "hosting_details": hosting_details,
            "has_details": has_details,
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_1_5",
                json_data=header_1_5_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Architecture
    if "header_2" not in existing_sections:
        header_2_data = {
            "description": (
                "A solution's architecture describes how the various elements "
                "fit together - the Business Processes and the Functions "
                "responsible for them, information used and generated by the "
                "business, application and infrastructure capabilities."
            ),
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_2",
                json_data=header_2_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # High Level Technical Architecture Diagram
    if "header_2_1" not in existing_sections:
        architecture_response = spi_psi_responses.get(10)

        architecture_filename = (
            architecture_response.filename
            if architecture_response
            and architecture_response.filename
            else ""
        )

        image_links = []

        if architecture_filename:
            image_names = [
                file_name.strip()
                for file_name in architecture_filename.split("||")
                if file_name.strip()
            ]

            base_path = os.path.join(
                settings.MEDIA_ROOT,
                f"requestor/{request_details.sgp_id}",
            )

            for file_name in image_names:
                full_path = os.path.join(base_path, file_name)

                if not os.path.exists(full_path):
                    continue

                image_links.append(
                    {
                        "file_name": file_name,
                        "url": (
                            f"{settings.BACKEND_DOMAIN}/storage/"
                            f"serve-architecture-files/"
                            f"{request_details.sgp_id}/"
                            f"{file_name}/"
                        ),
                    }
                )

        header_2_1_data = {
            "image_links": image_links,
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_2_1",
                json_data=header_2_1_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # Assessment Overview
    if "header_3" not in existing_sections:
        header_3_data = {
            "description": "GISG and other members of the ITS Global team, working in collaboration with the project team, undertook the following activities to understand the solution's potential technology risks. In addition to these activities, GISG reconciles the solution's architectural approaches to meet KPMGI's various security requirements.",
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_3",
                json_data=header_3_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # header_3_1: Assessment Overview
    if "header_3_1" not in existing_sections:
        go_live_date = (
            request_details.go_live_date.isoformat()
            if request_details.go_live_date
            else None
        )

        solution_name = request_details.solution_name or ""

        header_3_1_data = {
            "description": (
                "In determining this solution's residual risk, the technology "
                "security and information management teams adjudicate each "
                "finding against the likely threat(s), the vulnerabilities "
                "severity and the potential impact. This section presents a "
                "summary of any outstanding high and medium risk items."
            ),
            "events": [
                {
                    "event_name": (
                        f"Architecture Review - {solution_name} environment"
                    ),
                    "test_date": go_live_date,
                    "in_house": False,
                    "third_party": False,
                    "result": "",
                    "scope": "",
                },
                {
                    "event_name": (
                        f"Penetration Test - {solution_name} environment"
                    ),
                    "test_date": go_live_date,
                    "in_house": False,
                    "third_party": False,
                    "result": "",
                    "scope": "",
                },
                {
                    "event_name": (
                        f"Final Static Code Analysis - "
                        f"{solution_name} environment"
                    ),
                    "test_date": go_live_date,
                    "in_house": False,
                    "third_party": False,
                    "result": "",
                    "scope": "",
                },
            ],
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_3_1",
                json_data=header_3_1_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # header_3_2: Security Controls
    if "header_3_2" not in existing_sections:
        header_3_2_data = CONTROLS_DICT

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_3_2",
                json_data=header_3_2_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    if "header_4" not in existing_sections:
        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_4",
                json_data={},
                request=request_details,
                created_by=user,
                needs_refresh=False,
                is_active=1,
            )
        )

    # header_5: Additional Business Considerations
    if "header_5" not in existing_sections:
        header_5_data = {
            "is_enabled": True,
            "description": "",
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_5",
                json_data=header_5_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    # header_support_team: Key Contact Details
    if "header_support_team" not in existing_sections:
        header_support_team_data = {
            "contacts": [
                {
                    "role": "Business Sponsor",
                    "name": " ".join(
                        filter(
                            None,
                            [
                                request_details.business_sponsor_first_name,
                                request_details.business_sponsor_last_name,
                            ],
                        )
                    ),
                    "email": request_details.bussiness_sponser or "",
                },
                {
                    "role": "Business Lead",
                    "name": " ".join(
                        filter(
                            None,
                            [
                                request_details.business_lead_first_name,
                                request_details.business_lead_last_name,
                            ],
                        )
                    ),
                    "email": request_details.business_lead or "",
                },
                {
                    "role": "Project Manager",
                    "name": " ".join(
                        filter(
                            None,
                            [
                                request_details.project_manager_first_name,
                                request_details.project_manager_last_name,
                            ],
                        )
                    ),
                    "email": request_details.project_manager or "",
                },
                {
                    "role": "Solution Architect",
                    "name": " ".join(
                        filter(
                            None,
                            [
                                request_details.its_arch_first_name,
                                request_details.its_arch_last_name,
                            ],
                        )
                    ),
                    "email": request_details.its_arch or "",
                },
            ]
        }

        sections_to_create.append(
            SarTemplateJsonData(
                header_name="header_support_team",
                json_data=header_support_team_data,
                request=request_details,
                created_by=user,
                is_active=1,
            )
        )

    if sections_to_create:
        created_sections = SarTemplateJsonData.objects.bulk_create(
            sections_to_create
        )

        for section in created_sections:
            existing_sections[section.header_name] = section

    return {
        header_name: section.json_data or {}
        for header_name, section in existing_sections.items()
    }
