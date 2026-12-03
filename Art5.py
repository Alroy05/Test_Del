


from collections import defaultdict
from datetime import date, datetime
from html import escape, unescape
from urllib.parse import urlparse, quote
from bs4 import BeautifulSoup
from django.conf import settings
from django.utils import timezone
import re

from app.models.default_template_data import DefaultTemplateData
from app.models.sar_template_data import SarTemplateData
from app.models.sar_template_data_history import SarTemplateDataHistory
from app.models.sar_template_json_data import SarTemplateJsonData


RISK_COLOR_MAP = {
    "LOW": "#00B050",
    "MEDIUM": "#FFC000",
    "HIGH": "#FF0000",
}


def update_inline_style(
    style: str,
    property_name: str,
    property_value: str,
):

    style_properties = {}

    for declaration in (style or "").split(";"):
        declaration = declaration.strip()

        if not declaration or ":" not in declaration:
            continue

        name, value = declaration.split(":", 1)

        style_properties[name.strip().lower()] = (
            value.strip()
        )

    style_properties[property_name.lower()] = (
        property_value
    )

    return ";".join(
        f"{name}:{value}"
        for name, value in style_properties.items()
    ) + ";"

# header_first_page

def ingest_header_first_page_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError("html_content must be a non-empty string.")

    if not isinstance(json_data, dict):
        raise ValueError("json_data must be a dictionary.")

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(decoded_html, "html.parser")

    solution_name = str(
        json_data.get("solution_name") or ""
    ).strip()

    version = str(
        json_data.get("version") or ""
    ).strip()

    apm_solution_id = str(
        json_data.get("apm_solution_id") or ""
    ).strip()

    overall_risk = str(
        json_data.get("overall_risk") or "LOW"
    ).strip().upper()

    if overall_risk not in RISK_COLOR_MAP:
        overall_risk = "LOW"

    risk_color = RISK_COLOR_MAP[overall_risk]

    go_live_date = format_first_page_date(
        json_data.get("go_live_date")
    )

    backend_domain = settings.BACKEND_DOMAIN
    base_image_url = (
        f"{backend_domain}/storage/serve-public-files/templates/img"
    )

    # ---------------------------------------------------------
    # 1. Inject solution name
    # ---------------------------------------------------------
    upper_container = soup.select_one("div.upper")

    if upper_container is None:
        raise ValueError(
            "Could not find the solution-name container: div.upper"
        )

    upper_container.clear()

    solution_words = solution_name.split()

    solution_chunks = [
        solution_words[index:index + 3]
        for index in range(0, len(solution_words), 3)
    ]

    solution_line_count = max(len(solution_chunks), 1)
    solution_line_height = 400 / solution_line_count

    for chunk in solution_chunks:
        paragraph = soup.new_tag("p")

        paragraph["style"] = (
            "margin-top:0in;"
            "margin-right:0in;"
            "margin-bottom:0in;"
            "margin-left:0.5in;"
            f"line-height:{solution_line_height}px"
        )

        span = soup.new_tag("span")

        span["lang"] = "EN-AU"
        span["class"] = ["project_nm"] #type:ignore

        span["style"] = (
            "font-family:KPMG Bold,sans-serif;"
            "color:white;"
            "font-size:45.0pt;"
        )

        span.string = " ".join(chunk)

        paragraph.append(span)
        upper_container.append(paragraph)

    # ---------------------------------------------------------
    # 2. Inject version
    # ---------------------------------------------------------
    version_node = soup.find(
        string=lambda value: (
            isinstance(value, str)
            and value.strip() == "[Subtitle/Version]"
        )
    )

    if version_node is not None:
        version_node.replace_with(version)

    # ---------------------------------------------------------
    # 3. Inject overall risk and risk color
    # ---------------------------------------------------------
    risk_container = soup.select_one(
        ".comb_residual_view"
    )

    if risk_container is None:
        raise ValueError(
            "Could not find the risk container: "
            ".comb_residual_view"
        )

    risk_span = risk_container.find("span")

    if risk_span is None:
        raise ValueError(
            "Could not find the risk span inside "
            ".comb_residual_view"
        )

    risk_span.string = overall_risk

    risk_span["style"] = update_inline_style(
        style=risk_span.get("style", ""), #type: ignore
        property_name="color",
        property_value=risk_color,
    )

    # ---------------------------------------------------------
    # 4. Inject APM/TPM ID
    # ---------------------------------------------------------
    apm_text_node = soup.find(
        string=lambda value: (
            isinstance(value, str)
            and "APM/TPM #" in value
        )
    )

    if apm_text_node is None:
        raise ValueError(
            "Could not find the APM/TPM field."
        )

    apm_span = apm_text_node.parent

    if apm_span is None:
        raise ValueError(
            "Could not find the APM/TPM span."
        )

    apm_span.string = (
        f"APM/TPM #{apm_solution_id}"
        if apm_solution_id
        else "APM/TPM #"
    )

    apm_paragraph = apm_span.find_parent("p")

    if apm_paragraph is None:
        raise ValueError(
            "Could not find the APM/TPM paragraph."
        )

    go_live_paragraph = apm_paragraph.find_previous_sibling("p")

    if go_live_paragraph is None:
        raise ValueError(
            "Could not find the go-live date paragraph."
        )

    go_live_span = go_live_paragraph.find("span")

    if go_live_span is None:
        raise ValueError(
            "Could not find the go-live date span."
        )

    # ---------------------------------------------------------
    # 5. Update cover-page image URLs
    # ---------------------------------------------------------
    image2 = soup.select_one("img.image2")
    image3 = soup.select_one("img.image3")

    if image2 is None:
        raise ValueError(
            "Could not find the first-page background image: img.image2"
        )

    if image3 is None:
        raise ValueError(
            "Could not find the first-page logo image: img.image3"
        )

    image2["src"] = (
        f"{base_image_url}/first_page_sar.jpg/"
    )

    image3["src"] = (
        f"{base_image_url}/logo_new.png/"
    )

    go_live_span.string = go_live_date

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def format_first_page_date(value):

    if not value:
        return ""

    if isinstance(value, datetime):
        parsed_date = value.date()

    elif isinstance(value, date):
        parsed_date = value

    elif isinstance(value, str):
        try:
            parsed_date = date.fromisoformat(
                value.strip()
            )
        except ValueError as exc:
            raise ValueError(
                "go_live_date must use YYYY-MM-DD format."
            ) from exc

    else:
        raise ValueError(
            "go_live_date must be a string, date, "
            "datetime, or null."
        )

    return parsed_date.strftime("%B %Y")


#header_second_page_revision


def ingest_revision_history_json(
    html_content: str,
    json_data,
    request_obj
) -> str:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if isinstance(json_data, dict):
        revisions = json_data.get("revisions", [])
    elif isinstance(json_data, list):
        revisions = json_data
    else:
        raise ValueError(
            "json_data must be a list or a dictionary "
            "containing a revisions list."
        )

    if not isinstance(revisions, list):
        raise ValueError(
            "revisions must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    revision_table = soup.select_one(
        "table#reviewer_his_row"
    )

    if revision_table is None:
        raise ValueError(
            "Could not find the revision-history table: "
            "table#reviewer_his_row"
        )

    table_body = revision_table.find("tbody")

    if table_body is None:
        table_body = soup.new_tag("tbody")
        revision_table.append(table_body)
    else:
        table_body.clear()

    for index, revision_item in enumerate(revisions):
        if not isinstance(revision_item, dict):
            raise ValueError(
                f"Revision at index {index} must be an object."
            )

        revision_id = revision_item.get("id")
        version = str(
            revision_item.get("version") or ""
        ).strip()
        author = str(
            revision_item.get("author") or ""
        ).strip()
        revision_text = str(
            revision_item.get("revision") or ""
        ).strip()

        formatted_date = format_revision_date(
            revision_item.get("date")
        )

        row = soup.new_tag("tr")

        if revision_id is not None:
            row["id"] = str(revision_id)

        for value in [
            version,
            author,
            formatted_date,
            revision_text,
        ]:
            cell = soup.new_tag("td")
            cell.string = value
            row.append(cell)

        table_body.append(row)

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def format_revision_date(value) -> str:
    if not value:
        return ""

    if isinstance(value, datetime):
        parsed_date = value

    elif isinstance(value, date):
        parsed_date = datetime.combine(
            value,
            datetime.min.time(),
        )

    elif isinstance(value, str):
        normalized_value = value.strip()

        if normalized_value.endswith("Z"):
            normalized_value = (
                normalized_value[:-1] + "+00:00"
            )

        try:
            parsed_date = datetime.fromisoformat(
                normalized_value
            )
        except ValueError:
            try:
                parsed_date = datetime.combine(
                    date.fromisoformat(normalized_value),
                    datetime.min.time(),
                )
            except ValueError as exc:
                raise ValueError(
                    "Revision date must use a valid ISO date "
                    "or ISO datetime format."
                ) from exc

    else:
        raise ValueError(
            "Revision date must be a string, date, "
            "datetime, or null."
        )

    if timezone.is_aware(parsed_date):
        parsed_date = timezone.localtime(parsed_date)

    day = parsed_date.day

    suffix = (
        "th"
        if 11 <= day <= 13
        else {
            1: "st",
            2: "nd",
            3: "rd",
        }.get(day % 10, "th")
    )

    return (
        f"{parsed_date.strftime('%B')} "
        f"{day}{suffix} "
        f"{parsed_date.year}"
    )


def ingest_reviewer_json(
    html_content: str,
    json_data,
    request_obj
) -> str:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if isinstance(json_data, dict):
        reviewers = json_data.get("reviewers", [])
    elif isinstance(json_data, list):
        reviewers = json_data
    else:
        raise ValueError(
            "json_data must be a reviewers list or a dictionary "
            "containing a reviewers list."
        )

    if not isinstance(reviewers, list):
        raise ValueError(
            "reviewers must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    reviewer_table = soup.select_one(
        "table#reviewer_row"
    )

    if reviewer_table is None:
        raise ValueError(
            "Could not find the reviewer table: "
            "table#reviewer_row"
        )

    table_body = reviewer_table.find("tbody")

    if table_body is None:
        table_body = soup.new_tag("tbody")
        reviewer_table.append(table_body)
    else:
        table_body.clear()

    for index, reviewer_item in enumerate(reviewers):
        if not isinstance(reviewer_item, dict):
            raise ValueError(
                f"Reviewer at index {index} must be an object."
            )

        reviewer_id = reviewer_item.get("id")

        reviewer_name = str(
            reviewer_item.get("reviewer") or ""
        ).strip()

        formatted_date = format_reviewer_date(
            reviewer_item.get("date")
        )

        row = soup.new_tag("tr")

        if reviewer_id is not None:
            row["id"] = str(reviewer_id)

        reviewer_cell = soup.new_tag("td")
        reviewer_cell.string = reviewer_name

        date_cell = soup.new_tag("td")

        append_ordinal_date(
            soup=soup,
            parent=date_cell,
            formatted_date=formatted_date,
        )

        row.append(reviewer_cell)
        row.append(date_cell)

        table_body.append(row)

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def format_reviewer_date(value) -> dict:

    if not value:
        return {
            "month": "",
            "day": "",
            "suffix": "",
            "year": "",
        }

    if isinstance(value, datetime):
        parsed_date = value

    elif isinstance(value, date):
        parsed_date = datetime.combine(
            value,
            datetime.min.time(),
        )

    elif isinstance(value, str):
        normalized_value = value.strip()

        if normalized_value.endswith("Z"):
            normalized_value = (
                normalized_value[:-1] + "+00:00"
            )

        try:
            parsed_date = datetime.fromisoformat(
                normalized_value
            )
        except ValueError:
            try:
                parsed_date = datetime.combine(
                    date.fromisoformat(normalized_value),
                    datetime.min.time(),
                )
            except ValueError as exc:
                raise ValueError(
                    "Reviewer date must use a valid ISO date "
                    "or ISO datetime format."
                ) from exc

    else:
        raise ValueError(
            "Reviewer date must be a string, date, "
            "datetime, or null."
        )

    if timezone.is_aware(parsed_date):
        parsed_date = timezone.localtime(parsed_date)

    day = parsed_date.day

    suffix = (
        "th"
        if 11 <= day <= 13
        else {
            1: "st",
            2: "nd",
            3: "rd",
        }.get(day % 10, "th")
    )

    return {
        "month": parsed_date.strftime("%B"),
        "day": day,
        "suffix": suffix,
        "year": parsed_date.year,
    }


def append_ordinal_date(
    soup,
    parent,
    formatted_date: dict,
):

    if not formatted_date["month"]:
        parent.string = ""
        return

    parent.append(
        f"{formatted_date['month']} "
        f"{formatted_date['day']}"
    )

    suffix_tag = soup.new_tag("sup")
    suffix_tag.string = formatted_date["suffix"]
    parent.append(suffix_tag)

    parent.append(
        f" {formatted_date['year']}"
    )


def ingest_header_1_1_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if (
        not isinstance(html_content, str)
        or not html_content.strip()
    ):
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    solution_name = str(
        request_obj.solution_name or ""
    ).strip()

    risk_statement = str(
        json_data.get("description") or ""
    ).strip()

    risk_status = str(
        json_data.get("risk_status") or "LOW"
    ).strip().upper()

    if risk_status not in RISK_COLOR_MAP:
        raise ValueError(
            f"Invalid risk_status '{risk_status}'. "
            f"Allowed values are: "
            f"{', '.join(RISK_COLOR_MAP.keys())}."
        )

    risk_color = RISK_COLOR_MAP[risk_status]

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    classification_element = None
    risk_statement_element = None

    for heading in soup.find_all("h5"):
        heading_text = heading.get_text(
            separator=" ",
            strip=True,
        )

        if "GISG classifies" in heading_text:
            classification_element = heading
            risk_statement_element = heading.find_previous(
                "h5"
            )
            break

    if classification_element is None:
        raise ValueError(
            "Could not find the GISG classification sentence."
        )

    solution_name_element = soup.new_tag("b")
    solution_name_element.string = solution_name

    solution_name_span = soup.new_tag("span")
    solution_name_span.append(solution_name_element)

    classification_element.clear()
    classification_element.append("GISG classifies ")
    classification_element.append(solution_name_span)
    classification_element.append(
        " as having an overall residual risk of:"
    )

    if risk_statement and risk_statement != solution_name:
        if risk_statement_element is None:
            raise ValueError(
                "Could not find the risk-statement element "
                "before the GISG classification sentence."
            )

        risk_statement_element.string = risk_statement

    risk_container = soup.select_one(
        ".overall_residual_risk"
    )

    if risk_container is None:
        raise ValueError(
            "Could not find the residual-risk container: "
            ".overall_residual_risk"
        )

    risk_span = risk_container.find("span")

    if risk_span is None:
        raise ValueError(
            "Could not find the residual-risk span inside "
            ".overall_residual_risk"
        )

    risk_span.string = risk_status

    risk_span["style"] = update_inline_style(
        style=str(
            risk_span.get("style", "")
        ),
        property_name="color",
        property_value=risk_color,
    )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html



def ingest_header_1_2_json(
    html_content,
    json_data,
    request_obj,
) -> str:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    description = str(
        json_data.get("description") or ""
    ).strip()

    if not description:
        return html_content

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    description_element = soup.find("h5")

    if description_element is None:
        raise ValueError(
            "Could not find the header_1_2 description element: h5"
        )

    description_element.clear()

    paragraphs = [
        paragraph.strip()
        for paragraph in description.split("\n\n")
        if paragraph.strip()
    ]

    for index, paragraph in enumerate(paragraphs):
        description_element.append(paragraph)

        if index < len(paragraphs) - 1:
            description_element.append(
                soup.new_tag("br")
            )
            description_element.append(
                soup.new_tag("br")
            )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def ingest_header_1_3_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    data_classification = json_data.get(
        "data_classification",
        {},
    )

    business_criticality = json_data.get(
        "business_criticality",
        {},
    )

    if not isinstance(data_classification, dict):
        raise ValueError(
            "data_classification must be a dictionary."
        )

    if not isinstance(business_criticality, dict):
        raise ValueError(
            "business_criticality must be a dictionary."
        )

    show_bc4 = bool(
        json_data.get(
            "show_bc4",
            business_criticality.get(
                "bc4_mission_critical",
                False,
            ),
        )
    )

    is_editable = bool(
        json_data.get("is_editable", True)
    )

    policy_url = str(
        json_data.get("policy_url") or ""
    ).strip()

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    # ---------------------------------------------------------
    # 1. Update policy URL
    # ---------------------------------------------------------
    policy_link = soup.find("a")

    if policy_link is None:
        raise ValueError(
            "Could not find the policy link."
        )

    policy_link["href"] = policy_url

    # ---------------------------------------------------------
    # 2. Set data-classification checkboxes
    # ---------------------------------------------------------
    classification_mapping = {
        "kpmg_public": bool(
            data_classification.get(
                "kpmg_public",
                False,
            )
        ),
        "kpmg_confidential": bool(
            data_classification.get(
                "kpmg_confidential",
                False,
            )
        ),
        "kpmg_high_confidential": bool(
            data_classification.get(
                "kpmg_restricted",
                False,
            )
        ),
    }

    for checkbox_id, is_checked in classification_mapping.items():
        checkbox = soup.find(
            "input",
            id=checkbox_id,
        )

        if checkbox is None:
            raise ValueError(
                f"Could not find checkbox: {checkbox_id}"
            )

        set_checkbox_state(
            checkbox=checkbox,
            is_checked=is_checked,
            is_editable=is_editable,
        )

    # ---------------------------------------------------------
    # 3. Add or remove BC4
    # ---------------------------------------------------------
    existing_bc4_checkbox = soup.find(
        "input",
        id="busi_bc4",
    )

    if show_bc4:
        if existing_bc4_checkbox is None:
            add_bc4_control(soup)

    else:
        if existing_bc4_checkbox is not None:
            remove_checkbox_control(
                checkbox=existing_bc4_checkbox,
            )

    # ---------------------------------------------------------
    # 4. Set business-criticality checkboxes
    # ---------------------------------------------------------
    criticality_mapping = {
        "busi_bc0": bool(
            business_criticality.get(
                "bc0_low_impact",
                False,
            )
        ),
        "busi_bc1": bool(
            business_criticality.get(
                "bc1_important",
                False,
            )
        ),
        "busi_bc2": bool(
            business_criticality.get(
                "bc2_critical",
                False,
            )
        ),
        "busi_bc3": bool(
            business_criticality.get(
                "bc3_essential",
                False,
            )
        ),
        "busi_bc4": bool(
            business_criticality.get(
                "bc4_mission_critical",
                False,
            )
        ),
    }

    for checkbox_id, is_checked in criticality_mapping.items():
        checkbox = soup.find(
            "input",
            id=checkbox_id,
        )

        # BC4 intentionally does not exist when show_bc4 is false.
        if checkbox is None and checkbox_id == "busi_bc4":
            continue

        if checkbox is None:
            raise ValueError(
                f"Could not find checkbox: {checkbox_id}"
            )

        set_checkbox_state(
            checkbox=checkbox,
            is_checked=is_checked,
            is_editable=is_editable,
        )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def set_checkbox_state(
    checkbox,
    is_checked: bool,
    is_editable: bool,
):
    if is_checked:
        checkbox["checked"] = "checked"
    else:
        checkbox.attrs.pop(
            "checked",
            None,
        )
    checkbox["disabled"] = "disabled"


def remove_checkbox_control(checkbox):
    """
    Remove a checkbox and its associated label, description,
    and following horizontal rule.
    """

    checkbox_id = checkbox.get("id")

    label = checkbox.find_previous(
        "label",
        attrs={"for": checkbox_id},
    )

    description = checkbox.find_next_sibling("h6")
    horizontal_rule = checkbox.find_next_sibling("hr")

    if label is not None:
        label.decompose()

    if description is not None:
        description.decompose()

    if horizontal_rule is not None:
        horizontal_rule.decompose()

    checkbox.decompose()


def add_bc4_control(soup):
    """
    Insert the BC4 control before the existing BC3 control.
    """

    bc3_checkbox = soup.find(
        "input",
        id="busi_bc3",
    )

    if bc3_checkbox is None:
        raise ValueError(
            "Could not find busi_bc3. "
            "BC4 cannot be inserted."
        )

    bc3_label = bc3_checkbox.find_previous(
        "label",
        attrs={"for": "busi_bc3"},
    )

    if bc3_label is None:
        raise ValueError(
            "Could not find the BC3 label. "
            "BC4 cannot be inserted."
        )

    bc4_label = soup.new_tag(
        "label",
        attrs={
            "for": "busi_bc4",
            "style": "width:200px;",
        },
    )

    bc4_heading = soup.new_tag(
        "h5",
        attrs={
            "class": "font-weight-bold",
        },
    )

    bc4_heading.string = (
        " BC4 - Mission Critical System "
    )

    bc4_label.append(bc4_heading)

    bc4_checkbox = soup.new_tag(
        "input",
        attrs={
            "style": "width:200px;",
            "type": "checkbox",
            "name": "business_cri",
            "id": "busi_bc4",
            "value": "busi_bc4",
        },
    )

    bc4_description = soup.new_tag("h6")
    bc4_description.string = (
        "Crucial to conducting business; Significant business "
        "impact if unavailable for even a short period. "
        "Recovery time ≤ 4 hours; Always On."
    )

    horizontal_rule = soup.new_tag("hr")

    bc3_label.insert_before(bc4_label)
    bc4_label.insert_after(bc4_checkbox)
    bc4_checkbox.insert_after(bc4_description)
    bc4_description.insert_after(horizontal_rule)


def ingest_header_1_4_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    checkbox_mapping = {
        "internal_client_service_delivery": "users_1",
        "internal_client_support_service": "users_2",
        "external_third_party_vendor": "users_3",
        "external_public": "users_4",
        "external_client": "users_5",
    }

    for json_key, checkbox_value in checkbox_mapping.items():
        checkbox = soup.find(
            "input",
            attrs={
                "type": "checkbox",
                "value": checkbox_value,
            },
        )

        # Fallback to the name attribute if value is unavailable.
        if checkbox is None:
            checkbox = soup.find(
                "input",
                attrs={
                    "type": "checkbox",
                    "name": checkbox_value,
                },
            )

        if checkbox is None:
            raise ValueError(
                f"Could not find the checkbox for {json_key}: "
                f"{checkbox_value}"
            )

        is_checked = bool(
            json_data.get(json_key, False)
        )

        if is_checked:
            checkbox["checked"] = "checked"
        else:
            checkbox.attrs.pop(
                "checked",
                None,
            )

        checkbox["disabled"] = "disabled"
    
    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def ingest_header_1_5_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    hosting_model = str(
        json_data.get("hosting_model") or ""
    ).strip()

    hosting_details = str(
        json_data.get("hosting_details") or ""
    ).strip()

    has_details = bool(
        json_data.get("has_details", False)
    )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    hosting_model_element = soup.find("h5")

    if hosting_model_element is None:
        raise ValueError(
            "Could not find the header_1_5 hosting model element: h5"
        )

    hosting_model_element.clear()
    hosting_model_element.append(hosting_model)

    existing_details_element = soup.select_one(
        "h5.hosting-details"
    )

    if has_details and hosting_details:
        if existing_details_element is None:
            details_container = (
                hosting_model_element.parent
            )

            if details_container is None:
                raise ValueError(
                    "Could not find the hosting-details container."
                )

            existing_details_element = soup.new_tag(
                "h5"
            )

            existing_details_element["class"] = [      #type:ignore
                "hosting-details"
            ]

            details_container.append(
                existing_details_element
            )

        existing_details_element.clear()

        paragraphs = [
            paragraph.strip()
            for paragraph in hosting_details.split("\n\n")
            if paragraph.strip()
        ]

        for index, paragraph in enumerate(paragraphs):
            existing_details_element.append(paragraph)

            if index < len(paragraphs) - 1:
                existing_details_element.append(
                    soup.new_tag("br")
                )
                existing_details_element.append(
                    soup.new_tag("br")
                )

    elif existing_details_element is not None:
        existing_details_element.decompose()

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


DEFAULT_HEADER_2_DESCRIPTION = (
    "A solution's architecture describes how the various elements fit "
    "together - the Business Processes and the Functions responsible for "
    "them, information used and generated by the business, application and "
    "infrastructure capabilities."
)


def is_custom_header_2_description(description):
    """
    True when the description is neither empty nor the default sentence.
    Only letters/digits are compared, so ' vs ’, "-" vs "–" and spacing do
    not matter. Used by the HTML -> JSON migration.
    """
    text = re.sub(r"[^a-z0-9]+", "", str(description or "").lower())
    default = re.sub(r"[^a-z0-9]+", "", DEFAULT_HEADER_2_DESCRIPTION.lower())
    return bool(text) and text != default


def _rewrite_html(html_content, edit):
    """Decode (if HTML-escaped), let ``edit(soup)`` change it, re-encode."""
    was_html_encoded = "&lt;" in html_content and "&gt;" in html_content
    soup = BeautifulSoup(
        unescape(html_content) if was_html_encoded else html_content,
        "html.parser",
    )
    edit(soup)
    rendered_html = str(soup)
    return escape(rendered_html, quote=False) if was_html_encoded else rendered_html


def _append_paragraphs(soup, element, text):
    """"\\n\\n"-separated paragraphs, joined with <br><br>."""
    paragraphs = [part.strip() for part in str(text or "").split("\n\n") if part.strip()]
    for index, paragraph in enumerate(paragraphs):
        element.append(paragraph)
        if index < len(paragraphs) - 1:
            element.append(soup.new_tag("br"))
            element.append(soup.new_tag("br"))


def ingest_header_2_json(html_content: str, json_data: dict, request_obj) -> str:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError("html_content must be a non-empty string.")

    if not isinstance(json_data, dict):
        raise ValueError("json_data must be a dictionary.")

    description = (
        str(json_data.get("description") or "").strip()
        or DEFAULT_HEADER_2_DESCRIPTION
    )

    def edit(soup):
        description_element = soup.find("h5")
        if description_element is None:
            raise ValueError("Could not find the header_2 description element: h5")
        description_element.clear()
        _append_paragraphs(soup, description_element, description)

    return _rewrite_html(html_content, edit)


def ingest_header_2_1_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:


    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    image_links = json_data.get("image_links", [])

    if not isinstance(image_links, list):
        raise ValueError(
            "image_links must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    image_container = soup.select_one(
        "#header_2_1_img_show"
    )

    if image_container is None:
        raise ValueError(
            "Could not find the architecture image container: "
            "#header_2_1_img_show"
        )

    image_container.clear()

    for index, image_data in enumerate(image_links):
        if not isinstance(image_data, dict):
            raise ValueError(
                f"Image at index {index} must be an object."
            )

        file_name = str(
            image_data.get("file_name") or ""
        ).strip()

        if not file_name:
            raise ValueError(
                f"Image at index {index} must contain file_name."
            )

        image_url = image_data.get("url", None)

        if not image_url:
            continue

        image_element = soup.new_tag("img")

        image_element["class"] = "architecture_img"

        image_element["src"] = image_url

        image_element["alt"] = file_name

        image_element["data-file-name"] = file_name

        image_element["style"] = (
            "width:100%;"
            "display:block;"
            "margin-left:auto;"
            "margin-right:auto;"
        )

        image_container.append(image_element)
        image_container.append(
            soup.new_tag("br")
        )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def replace_element_with_paragraph_text(
    soup,
    element,
    text: str,  
):
    """
    Replace an element's contents while preserving paragraphs
    separated by blank lines.
    """

    element.clear()

    paragraphs = [
        paragraph.strip()
        for paragraph in text.split("\n\n")
        if paragraph.strip()
    ]

    for index, paragraph in enumerate(paragraphs):
        element.append(paragraph)

        if index < len(paragraphs) - 1:
            element.append(
                soup.new_tag("br")
            )
            element.append(
                soup.new_tag("br")
            )

def ingest_header_3_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    description = str(
        json_data.get("description") or ""
    ).strip()

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    description_element = soup.find("h5")

    if description_element is None:
        raise ValueError(
            "Could not find the header_3 description element: h5"
        )

    replace_element_with_paragraph_text(
        soup=soup,
        element=description_element,
        text=description,
    )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html

def create_event_radio_buttons(
    soup,
    event_index: int,
    in_house: bool,
    third_party: bool,
):
    """
    Create In-house and Third Party radio buttons.

    The radio name is unique for each event so selecting a radio
    button in one event does not affect another event.
    """

    radio_container = soup.new_tag("div")

    radio_group_name = (
        f"radio_button_event_{event_index}"
    )

    in_house_id = (
        f"radio_in_house_event_{event_index}"
    )

    third_party_id = (
        f"radio_third_party_event_{event_index}"
    )

    # In-house radio
    in_house_radio = soup.new_tag(
        "input",
        attrs={
            "id": in_house_id,
            "value": "in_house",
            "class": "radio_event",
            "name": radio_group_name,
            "type": "radio",
        },
    )

    if in_house:
        in_house_radio["checked"] = "checked"

    in_house_label = soup.new_tag(
        "label",
        attrs={
            "for": in_house_id,
        },
    )
    in_house_label.string = "In-house"

    # Third Party radio
    third_party_radio = soup.new_tag(
        "input",
        attrs={
            "id": third_party_id,
            "value": "third_party",
            "class": "radio_event",
            "name": radio_group_name,
            "type": "radio",
        },
    )

    if third_party:
        third_party_radio["checked"] = "checked"

    third_party_label = soup.new_tag(
        "label",
        attrs={
            "for": third_party_id,
        },
    )
    third_party_label.string = "Third Party"

    radio_container.append(in_house_radio)
    radio_container.append(in_house_label)
    radio_container.append(" ")

    radio_container.append(third_party_radio)
    radio_container.append(third_party_label)

    return radio_container


def add_header_3_1_event_rows(
    soup,
    table_body,
    event_index: int,
    event_name: str,
    test_date: str,
    result: str,
    scope: str,
    in_house: bool,
    third_party: bool,
):
    """
    Add two physical table rows for one event.

    First row:
    - Event name
    - Test date
    - Result

    Second row:
    - Scope
    """

    result_row = soup.new_tag("tr")
    scope_row = soup.new_tag("tr")

    # ---------------------------------------------------------
    # Event name cell
    # ---------------------------------------------------------
    event_cell = soup.new_tag("td")
    event_cell["rowspan"] = "2"
    event_cell.append(event_name)

    # The first event is Architecture Review and does not
    # require In-house or Third Party radio buttons.
    if event_index > 0:
        radio_container = create_event_radio_buttons(
            soup=soup,
            event_index=event_index,
            in_house=in_house,
            third_party=third_party,
        )

        event_cell.append(radio_container)

    # ---------------------------------------------------------
    # Test date cell
    # ---------------------------------------------------------
    date_cell = soup.new_tag("td")
    date_cell["rowspan"] = "2"

    date_span = soup.new_tag("span")
    date_span.string = test_date

    date_cell.append(date_span)

    # ---------------------------------------------------------
    # Result cell
    # ---------------------------------------------------------
    result_cell = soup.new_tag("td")
    result_cell.append("Result:")

    if result:
        result_cell.append(" ")
        result_cell.append(result)

    # ---------------------------------------------------------
    # Scope cell
    # ---------------------------------------------------------
    scope_cell = soup.new_tag("td")
    scope_cell.append("Scope:")

    if scope:
        scope_cell.append(" ")
        scope_cell.append(scope)

    result_row.append(event_cell)
    result_row.append(date_cell)
    result_row.append(result_cell)

    scope_row.append(scope_cell)

    table_body.append(result_row)
    table_body.append(scope_row)

from datetime import date, datetime


def format_header_3_1_date(value) -> str:
    """
    Convert an ISO date, ISO datetime, or year-month value into:

        Sep 2026

    Supported string formats include:

        2026-09-25
        2026-09
        2026-09-25T10:30:00
        2026-09-25T10:30:00Z
    """

    if not value:
        return ""

    if isinstance(value, datetime):
        parsed_date = value.date()

    elif isinstance(value, date):
        parsed_date = value

    elif isinstance(value, str):
        normalized_value = value.strip()

        if normalized_value.endswith("Z"):
            normalized_value = normalized_value[:-1] + "+00:00"

        try:
            # Handle YYYY-MM by assigning the first day of the month.
            if len(normalized_value) == 7:
                parsed_date = datetime.strptime(
                    normalized_value,
                    "%Y-%m",
                ).date()
            else:
                parsed_date = datetime.fromisoformat(
                    normalized_value
                ).date()

        except ValueError as exc:
            raise ValueError(
                "Event test_date must use a valid ISO date, "
                "ISO datetime, or YYYY-MM format."
            ) from exc

    else:
        raise ValueError(
            "Event test_date must be a string, date, "
            "datetime, or null."
        )

    return parsed_date.strftime("%b %Y")


def ingest_header_3_1_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    description = str(
        json_data.get("description") or ""
    ).strip()

    events = json_data.get("events", [])

    if not isinstance(events, list):
        raise ValueError(
            "header_3_1.events must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    # ---------------------------------------------------------
    # 1. Update description
    # ---------------------------------------------------------
    description_element = soup.find("h5")

    if description_element is None:
        raise ValueError(
            "Could not find the header_3_1 description element: h5"
        )

    replace_element_with_paragraph_text(
        soup=soup,
        element=description_element,
        text=description,
    )

    # ---------------------------------------------------------
    # 2. Locate events table
    # ---------------------------------------------------------
    events_table = soup.select_one(
        "table.table.table-bordered"
    )

    if events_table is None:
        raise ValueError(
            "Could not find the header_3_1 events table."
        )

    table_body = events_table.find("tbody")

    if table_body is None:
        table_body = soup.new_tag("tbody")
        events_table.append(table_body)
    else:
        # Remove every previously generated event row.
        table_body.clear()

    # ---------------------------------------------------------
    # 3. Rebuild all event rows from JSON
    # ---------------------------------------------------------
    for event_index, event_data in enumerate(events):
        if not isinstance(event_data, dict):
            raise ValueError(
                f"Event at index {event_index} must be an object."
            )

        event_name = str(
            event_data.get("event_name") or ""
        ).strip()

        test_date = format_header_3_1_date(
            event_data.get("test_date")
        )

        result = str(
            event_data.get("result") or ""
        ).strip()

        scope = str(
            event_data.get("scope") or ""
        ).strip()

        in_house = bool(
            event_data.get("in_house", False)
        )

        third_party = bool(
            event_data.get("third_party", False)
        )

        if in_house and third_party:
            raise ValueError(
                f"Event at index {event_index} cannot have both "
                "in_house and third_party selected."
            )

        add_header_3_1_event_rows(
            soup=soup,
            table_body=table_body,
            event_index=event_index,
            event_name=event_name,
            test_date=test_date,
            result=result,
            scope=scope,
            in_house=in_house,
            third_party=third_party,
        )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


STATUS_CONFIG = {
    "": {
        "label": "-",
        "value": "0",
        "background_color": "",
    },
    "implemented": {
        "label": "Implemented",
        "value": "1",
        "background_color": "#A8D08D",
    },
    "partially_implemented": {
        "label": "Partially Implemented",
        "value": "2",
        "background_color": "#FFE599",
    },
    "gap": {
        "label": "Gap",
        "value": "3",
        "background_color": "#F4B083",
    },
    "not_assessed": {
        "label": "Not Assessed",
        "value": "4",
        "background_color": "#D0CECE",
    },
    "not_applicable": {
        "label": "Not Applicable",
        "value": "5",
        "background_color": "#FFFFFF",
    },
}

YES_NO_CONTROL_KEYS = {
    "exceptions_kpmg_or_third_party",
    "risk_acceptances_kpmg_or_third_party",
}


YES_NO_STATUS_CONFIG = {
    "": {
        "label": "-",
        "value": "0",
        "background_color": "#FFFFFF",
    },
    "yes": {
        "label": "Yes",
        "value": "1",
        "background_color": "#FFFFFF",
    },
    "no": {
        "label": "No",
        "value": "2",
        "background_color": "#FFFFFF",
    },
}


# CATEGORY_TITLE_MAPPING = {
#     "governance_and_strategy": "Governance and Strategy",
#     "vul_management": "Posture and Vulnerability Management",
#     "identity_management": "Identity Management",
#     "privilege_access": "Privilege Access",
#     "endpoint_security": "Endpoint Security",
#     "network_security": "Network Security",
#     "devops_security": "DevOps Security",
#     "data_protection": "Data Protection",
#     "backup_recovery": "Backup and Recovery",
#     "logging_threat_detection": "Logging & Threat Detection",
# }

OLD_CATEGORY_TITLE_MAPPING = {
    "governance_and_strategy": "Governance and Strategy",
    "vul_management": "Posture and Vulnerability Management",
    "identity_management": "Identity Management",
    "privilege_access": "Privilege Access",
    "endpoint_security": "Endpoint Security",
    "network_security": "Network Security",
    "devops_security": "DevOps Security",
    "data_protection": "Data Protection",
    "backup_recovery": "Backup and Recovery",
    "logging_threat_detection": "Logging & Threat Detection",
}


NEW_CATEGORY_TITLE_MAPPING = {
    "governance_and_independent_assurance": (
        "Governance & Independent Assurance"
    ),
    "posture_and_vulnerability_management": (
        "Posture & Vulnerability Management"
    ),
    "identity_and_access_management": (
        "Identity & Access Management"
    ),
    "endpoint_and_workload_security": (
        "Endpoint & Workload Security"
    ),
    "network_security": "Network Security",
    "data_protection": "Data Protection",
    "operations_and_resilience": (
        "Operations & Resilience"
    ),
    "logging_and_monitoring": (
        "Logging & Monitoring"
    ),
    "ai_security": "AI Security",
}


def normalize_text(value: str) -> str:
    return " ".join(
        str(value or "").split()
    ).strip().lower()


def update_implementation_cell(
    cell,
    implementation_details: str,
    placeholder_text: str,
):
    cell.clear()

    if implementation_details:
        cell.append(implementation_details)
        cell["data-is-placeholder"] = "false"

    elif placeholder_text:
        cell.append(
            f"[{placeholder_text}]"
        )
        cell["data-is-placeholder"] = "true"

    else:
        cell.append("-")
        cell["data-is-placeholder"] = "true"


def create_security_status_select(
    soup,
    selected_value: str,
):
    select_element = soup.new_tag(
        "select",
        attrs={
            "class": (
                "w-full border border-gray-300 rounded-md p-2 "
                "text-sm focus:outline-none focus:ring-2 "
                "focus:ring-blue-500 header_security_status"
            ),
        },
    )

    options = [
        {
            "value": "0",
            "label": "Select Status",
            "color": "",
        },
        {
            "value": "1",
            "label": "Implemented",
            "color": "#A8D08D",
        },
        {
            "value": "2",
            "label": "Partially Implemented",
            "color": "#FFE599",
        },
        {
            "value": "3",
            "label": "Gap",
            "color": "#F4B083",
        },
        {
            "value": "4",
            "label": "Not Assessed",
            "color": "#D0CECE",
        },
        {
            "value": "5",
            "label": "Not Applicable",
            "color": "#FFFFFF",
        },
    ]

    for option_data in options:
        option = soup.new_tag(
            "option",
            attrs={
                "value": option_data["value"],
            },
        )

        option.string = option_data["label"]

        if option_data["color"]:
            option["style"] = (
                f"background-color:{option_data['color']}"
            )

        if option_data["value"] == selected_value:
            option["selected"] = "selected"

        select_element.append(option)

    return select_element


def update_comment_cell(
    soup,
    cell,
    comment: str,
):
    cell.clear()

    cell.append(
        comment if comment else "-"
    )

    cell.append(
        soup.new_tag("br")
    )

def update_status_cell(
    soup,
    cell,
    status: str,
    control_key: str,
):
    if control_key in YES_NO_CONTROL_KEYS:
        status_config = YES_NO_STATUS_CONFIG[status]
    else:
        status_config = STATUS_CONFIG[status]

    status_label = status_config["label"]
    background_color = status_config["background_color"]

    cell.clear()

    if background_color:
        cell["style"] = update_inline_style(
            style=cell.get("style", ""),
            property_name="background-color",
            property_value=background_color,
        )
    else:
        cell.attrs.pop("style", None)

    status_value_element = soup.new_tag(
        "div",
        attrs={
            "class": "header_3_4_security_value",
        },
    )

    status_value_element.string = status_label

    cell.append(status_value_element)



def update_security_control_row(
    soup,
    row,
    control: dict,
):
    cells = row.find_all(
        "td",
        recursive=False,
    )

    if len(cells) < 4:
        raise ValueError(
            "Each security-control row must contain at least "
            "four td elements."
        )

    requirement_cell = cells[0]
    implementation_cell = cells[1]
    status_cell = cells[2]
    comment_cell = cells[3]

    control_key = str(
        control.get("key") or ""
    ).strip()

    status = str(
        control.get("status") or ""
    ).strip().lower()

    implementation_details = str(
        control.get("implementation_details") or ""
    ).strip()

    placeholder_text = str(
        control.get("placeholder_text") or ""
    ).strip()

    comment = str(
        control.get("comment") or ""
    ).strip()

    if control_key in YES_NO_CONTROL_KEYS:
        allowed_statuses = YES_NO_STATUS_CONFIG
    else:
        allowed_statuses = STATUS_CONFIG

    if status not in allowed_statuses:
        raise ValueError(
            f"Invalid status '{status}' for control "
            f"'{control_key}'. Allowed values are: "
            f"{', '.join(repr(value) for value in allowed_statuses)}."
        )

    row["data-control-key"] = control_key

    # Preserve the existing title and explanatory text in column 1.
    requirement_cell["data-control-key"] = control_key

    update_implementation_cell(
        cell=implementation_cell,
        implementation_details=implementation_details,
        placeholder_text=placeholder_text,
    )

    update_status_cell(
        soup=soup,
        cell=status_cell,
        status=status,
        control_key=control_key,
    )

    update_comment_cell(
        soup=soup,
        cell=comment_cell,
        comment=comment,
    )



def find_security_category_table(
    soup,
    category_title: str,
):
    expected_title = normalize_text(category_title)

    for table in soup.find_all("table"):
        heading = table.select_one(
            "thead tr:first-child th"
        )

        if heading is None:
            continue

        actual_title = normalize_text(
            heading.get_text(
                separator=" ",
                strip=True,
            )
        )

        if actual_title == expected_title:
            return table

    return None

def ingest_header_3_2_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    controls = json_data.get("controls", [])
    is_new = json_data.get("is_new", False)

    if not isinstance(controls, list):
        raise ValueError(
            "header_3_2.controls must be a list."
        )

    if is_new:
        category_title_mapping = (
            NEW_CATEGORY_TITLE_MAPPING
        )
    else:
        old_template = (
            DefaultTemplateData.objects
            .filter(
                header_name="header_3_2",
                is_active=3,
            )
            .order_by("-id")
            .first()
        )

        html_content = (
            old_template.header_data
        )
        category_title_mapping = (
            OLD_CATEGORY_TITLE_MAPPING
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    controls_by_category = defaultdict(list)

    for index, control in enumerate(controls):
        if not isinstance(control, dict):
            raise ValueError(
                f"Control at index {index} must be an object."
            )

        category = str(
            control.get("category") or ""
        ).strip()

        if not category:
            raise ValueError(
                f"Control at index {index} does not contain "
                "a category."
            )

        if category not in category_title_mapping:
            raise ValueError(
                f"Unsupported category '{category}' for control "
                f"at index {index}."
            )

        controls_by_category[category].append(control)

    processed_categories = set()

    for category, category_controls in controls_by_category.items():
        category_title = category_title_mapping[category]

        category_table = find_security_category_table(
            soup=soup,
            category_title=category_title,
        )

        if category_table is None:
            raise ValueError(
                f"Could not find the table for category: "
                f"{category_title}"
            )

        table_body = category_table.find("tbody")

        if table_body is None:
            raise ValueError(
                f"Could not find tbody for category: "
                f"{category_title}"
            )

        table_rows = table_body.find_all(
            "tr",
            recursive=False,
        )

        if len(table_rows) != len(category_controls):
            raise ValueError(
                f"Control count mismatch for {category_title}. "
                f"JSON contains {len(category_controls)} controls, "
                f"but HTML contains {len(table_rows)} rows."
            )

        for row_index, control in enumerate(category_controls):
            update_security_control_row(
                soup=soup,
                row=table_rows[row_index],
                control=control,
            )

        processed_categories.add(category)

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def ingest_header_5_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    is_enabled = json_data.get("is_enabled", False)

    if not isinstance(is_enabled, bool):
        raise ValueError(
            "is_enabled must be a Boolean value."
        )

    description = str(
        json_data.get("description") or ""
    ).strip()

    if not is_enabled:
        description = ""

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    description_element = soup.find("h5")

    if description_element is None:
        raise ValueError(
            "Could not find the header_5 description element: h5"
        )

    description_element.clear()

    if description:
        paragraphs = [
            paragraph.strip()
            for paragraph in description.split("\n\n")
            if paragraph.strip()
        ]

        for index, paragraph in enumerate(paragraphs):
            description_element.append(paragraph)

            if index < len(paragraphs) - 1:
                description_element.append(
                    soup.new_tag("br")
                )
                description_element.append(
                    soup.new_tag("br")
                )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def ingest_support_team_json(
    html_content: str,
    json_data: dict,
    request_obj
) -> str:

    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    contacts = json_data.get("contacts", [])

    if not isinstance(contacts, list):
        raise ValueError(
            "contacts must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    support_team_table = soup.select_one(
        "table#support_team_row"
    )

    if support_team_table is None:
        raise ValueError(
            "Could not find the support-team table: "
            "table#support_team_row"
        )

    table_body = support_team_table.find("tbody")

    if table_body is None:
        table_body = soup.new_tag("tbody")
        support_team_table.append(table_body)
    else:
        table_body.clear()

    for index, contact in enumerate(contacts):
        if not isinstance(contact, dict):
            raise ValueError(
                f"Contact at index {index} must be an object."
            )

        role = str(
            contact.get("role") or ""
        ).strip()

        name = str(
            contact.get("name") or ""
        ).strip()

        email = str(
            contact.get("email") or ""
        ).strip()

        row = soup.new_tag("tr")

        role_cell = soup.new_tag("td")
        role_cell.string = role

        name_cell = soup.new_tag("td")
        name_cell.string = name

        email_cell = soup.new_tag("td")
        email_cell.string = email

        row.append(role_cell)
        row.append(name_cell)
        row.append(email_cell)

        table_body.append(row)

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html


def format_addendum_date(value) -> str:
    if not value:
        return ""

    if isinstance(value, datetime):
        parsed_date = value.date()

    elif isinstance(value, date):
        parsed_date = value

    elif isinstance(value, str):
        normalized_value = value.strip()

        if normalized_value.endswith("Z"):
            normalized_value = (
                normalized_value[:-1] + "+00:00"
            )

        try:
            parsed_date = datetime.fromisoformat(
                normalized_value
            ).date()
        except ValueError:
            try:
                parsed_date = date.fromisoformat(
                    normalized_value
                )
            except ValueError as exc:
                raise ValueError(
                    "Addendum date must use a valid ISO date "
                    "or ISO datetime format."
                ) from exc

    else:
        raise ValueError(
            "Addendum date must be a string, date, "
            "datetime, or null."
        )

    return parsed_date.strftime("%B %d, %Y")


def append_addendum_event_rows(
    soup,
    table_body,
    event_data: dict,
    subsection_index: int,
    event_index: int,
):
    event_name = str(
        event_data.get("event_name") or ""
    ).strip()

    test_date = format_addendum_date(
        event_data.get("test_date")
    )

    result = str(
        event_data.get("result") or ""
    ).strip()

    scope = str(
        event_data.get("scope") or ""
    ).strip()

    event_id = event_data.get("id")

    result_row = soup.new_tag("tr")
    scope_row = soup.new_tag("tr")

    result_row["data-subsection-index"] = str(
        subsection_index
    )
    result_row["data-event-index"] = str(event_index)

    scope_row["data-subsection-index"] = str(
        subsection_index
    )
    scope_row["data-event-index"] = str(event_index)

    if event_id is not None:
        result_row["data-event-id"] = str(event_id)
        scope_row["data-event-id"] = str(event_id)

    # Event name
    event_cell = soup.new_tag("td")
    event_cell["rowspan"] = "2"
    event_cell.string = event_name

    # Test date
    date_cell = soup.new_tag("td")
    date_cell["rowspan"] = "2"

    date_span = soup.new_tag("span")
    date_span.string = test_date
    date_cell.append(date_span)

    # Result
    result_cell = soup.new_tag("td")
    result_cell.append("Result:")

    if result:
        result_cell.append(f" {result}")

    # Scope
    scope_cell = soup.new_tag("td")
    scope_cell.append("Scope:")

    if scope:
        scope_cell.append(f" {scope}")

    result_row.append(event_cell)
    result_row.append(date_cell)
    result_row.append(result_cell)

    scope_row.append(scope_cell)

    table_body.append(result_row)
    table_body.append(scope_row)


def create_addendum_subsection(
    soup,
    subsection_data: dict,
    subsection_index: int,
):
    subsection_number = f"7.{subsection_index}"
    testing_overview_number = (
        f"{subsection_number}.1"
    )

    subsection_id = subsection_data.get("id")

    subsection_date = format_addendum_date(
        subsection_data.get("date")
    )

    description = str(
        subsection_data.get("description") or ""
    ).strip()

    events = subsection_data.get("events", [])

    if not isinstance(events, list):
        raise ValueError(
            f"events for subsection at index "
            f"{subsection_index - 1} must be a list."
        )

    subsection_container = soup.new_tag(
        "div",
        attrs={
            "class": "addendum-subsection-item",
            "data-subsection-index": str(
                subsection_index
            ),
        },
    )

    if subsection_id is not None:
        subsection_container[
            "data-subsection-id"
        ] = str(subsection_id)

    heading_wrapper = soup.new_tag(
        "div",
        attrs={
            "class": (
                "col-xs-12 col-md-12 col-lg-12 p-t-2"
            ),
        },
    )

    heading_inner = soup.new_tag(
        "div",
        attrs={
            "style": (
                "max-width:83% !important;"
                "margin-left:auto;"
                "margin-right:auto;"
                "padding-top:10px;"
            ),
        },
    )

    subsection_heading = soup.new_tag(
        "h3",
        attrs={
            "class": (
                "text-[28px] text-kpmg-blue "
                "font-normal mb-2"
            ),
        },
    )

    subsection_heading.string = (
        f"{subsection_number} \u00a0\u00a0 "
        f"{subsection_date}"
    )

    heading_inner.append(subsection_heading)
    heading_wrapper.append(heading_inner)
    subsection_container.append(heading_wrapper)

    # ---------------------------------------------------------
    # Subsection description
    # ---------------------------------------------------------
    description_wrapper = soup.new_tag(
        "div",
        attrs={
            "style": (
                "max-width:83% !important;"
                "margin-left:auto;"
                "margin-right:auto;"
            ),
        },
    )

    description_inner = soup.new_tag("div")
    description_element = soup.new_tag("h5")

    paragraphs = [
        paragraph.strip()
        for paragraph in description.split("\n\n")
        if paragraph.strip()
    ]

    for paragraph_index, paragraph in enumerate(
        paragraphs
    ):
        description_element.append(paragraph)

        if paragraph_index < len(paragraphs) - 1:
            description_element.append(
                soup.new_tag("br")
            )
            description_element.append(
                soup.new_tag("br")
            )

    description_inner.append(description_element)
    description_wrapper.append(description_inner)
    subsection_container.append(description_wrapper)

    # ---------------------------------------------------------
    # Testing Overview heading and button
    # ---------------------------------------------------------
    testing_heading_wrapper = soup.new_tag(
        "div",
        attrs={
            "style": (
                "max-width:83% !important;"
                "margin-left:auto;"
                "margin-right:auto;"
                "padding-top:10px;"
            ),
        },
    )

    testing_heading = soup.new_tag(
        "h4",
        attrs={
            "class": (
                "text-[22px] text-kpmg-blue "
                "font-normal mt-1"
            ),
        },
    )

    testing_heading.string = (
        f"{testing_overview_number} "
        "\u00a0\u00a0 Testing Overview"
    )

    testing_heading_wrapper.append(testing_heading)
    subsection_container.append(
        testing_heading_wrapper
    )

    # ---------------------------------------------------------
    # Events table
    # ---------------------------------------------------------
    table_wrapper = soup.new_tag(
        "div",
        attrs={
            "style": (
                "max-width:83% !important;"
                "margin-left:auto;"
                "margin-right:auto;"
            ),
        },
    )

    event_table = soup.new_tag(
        "table",
        attrs={
            "class": "table table-bordered mt-2",
            "data-subsection-index": str(
                subsection_index
            ),
        },
    )

    table_head = soup.new_tag("thead")
    heading_row = soup.new_tag("tr")

    for column_name in [
        "Event (or version)",
        "Test Date",
        "Outcome",
    ]:
        heading_cell = soup.new_tag(
            "th",
            attrs={
                "style": "color:white;",
            },
        )

        heading_cell.string = column_name
        heading_row.append(heading_cell)

    table_head.append(heading_row)

    table_body = soup.new_tag("tbody")

    for event_index, event_data in enumerate(
        events,
        start=1,
    ):
        if not isinstance(event_data, dict):
            raise ValueError(
                f"Event at index {event_index - 1} "
                f"in subsection {subsection_index} "
                "must be an object."
            )

        append_addendum_event_rows(
            soup=soup,
            table_body=table_body,
            event_data=event_data,
            subsection_index=subsection_index,
            event_index=event_index,
        )

    event_table.append(table_head)
    event_table.append(table_body)

    table_wrapper.append(event_table)
    subsection_container.append(table_wrapper)

    return subsection_container


def ingest_addendum_header_json(
    html_content,
    json_data,
    request_obj,
) -> str:

    if (
        not isinstance(html_content, str)
        or not html_content.strip()
    ):
        raise ValueError(
            "html_content must be a non-empty string."
        )

    if not isinstance(json_data, dict):
        raise ValueError(
            "json_data must be a dictionary."
        )

    is_enabled = json_data.get(
        "is_enabled",
        False,
    )

    if not isinstance(is_enabled, bool):
        raise ValueError(
            "is_enabled must be a Boolean value."
        )

    subsections = json_data.get(
        "subsections",
        [],
    )

    if not isinstance(subsections, list):
        raise ValueError(
            "subsections must be a list."
        )

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    addendum_container = soup.select_one(
        ".addendum_subsection"
    )

    if addendum_container is None:
        raise ValueError(
            "Could not find the addendum subsection "
            "container: .addendum_subsection"
        )

    # Remove the default subsection and any previously
    # generated subsections.
    addendum_container.clear()

    if is_enabled:
        for subsection_index, subsection_data in enumerate(
            subsections,
            start=1,
        ):
            if not isinstance(subsection_data, dict):
                raise ValueError(
                    f"Subsection at index "
                    f"{subsection_index - 1} "
                    "must be an object."
                )

            subsection_element = (
                create_addendum_subsection(
                    soup=soup,
                    subsection_data=subsection_data,
                    subsection_index=subsection_index,
                )
            )

            addendum_container.append(
                subsection_element
            )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html

from html import escape, unescape

from bs4 import BeautifulSoup


def update_addendum_numbering(
    html_content: str,
    section_number: str,
) -> str:

    if (
        not isinstance(html_content, str)
        or not html_content.strip()
    ):
        return html_content

    section_number = str(
        section_number or ""
    ).strip()

    if not section_number:
        return html_content

    try:
        was_html_encoded = (
            "&lt;" in html_content
            and "&gt;" in html_content
        )

        decoded_html = (
            unescape(html_content)
            if was_html_encoded
            else html_content
        )

        soup = BeautifulSoup(
            decoded_html,
            "html.parser",
        )

        content_changed = False

        addendum_heading = None

        for heading in soup.find_all("h2"):
            heading_text = heading.get_text(
                separator=" ",
                strip=True,
            )

            if "addendum" in heading_text.lower():
                addendum_heading = heading
                break

        if addendum_heading is not None:
            expected_main_heading = (
                f"{section_number} "
                "\u00a0\u00a0 Addendum"
            )

            if (
                addendum_heading.get_text(
                    separator=" ",
                    strip=True,
                )
                != expected_main_heading
            ):
                addendum_heading.clear()
                addendum_heading.append(
                    expected_main_heading
                )
                content_changed = True
        subsection_items = soup.select(
            ".addendum-subsection-item"
        )

        for fallback_index, subsection_item in enumerate(
            subsection_items,
            start=1,
        ):
            subsection_index_value = subsection_item.get(
                "data-subsection-index"
            )

            try:
                subsection_index = int(
                    str(subsection_index_value)
                )
            except (TypeError, ValueError):
                subsection_index = fallback_index

            subsection_number = (
                f"{section_number}.{subsection_index}"
            )
            subsection_heading = subsection_item.find(
                "h3"
            )

            if subsection_heading is not None:
                current_heading_text = (
                    subsection_heading.get_text(
                        separator=" ",
                        strip=True,
                    )
                )

                heading_parts = (
                    current_heading_text.split(
                        maxsplit=1
                    )
                )

                subsection_date = (
                    heading_parts[1].strip()
                    if len(heading_parts) > 1
                    else ""
                )

                new_subsection_heading = (
                    f"{subsection_number} "
                    f"\u00a0\u00a0{subsection_date}"
                ).rstrip()

                subsection_heading.clear()
                subsection_heading.append(
                    new_subsection_heading
                )

                content_changed = True
            testing_heading = subsection_item.find(
                "h4"
            )

            if testing_heading is not None:
                new_testing_heading = (
                    f"{subsection_number}.1 "
                    "\u00a0\u00a0 Testing Overview"
                )

                testing_heading.clear()
                testing_heading.append(
                    new_testing_heading
                )

                content_changed = True

            subsection_table = subsection_item.find(
                "table"
            )

            if subsection_table is not None:
                subsection_table[
                    "data-subsection-index"
                ] = str(subsection_index)

            for event_row in subsection_item.find_all(
                "tr",
                attrs={
                    "data-subsection-index": True,
                },
            ):
                event_row[
                    "data-subsection-index"
                ] = str(subsection_index)

        if not content_changed:
            return html_content

        rendered_html = str(soup)

        if was_html_encoded:
            return escape(
                rendered_html,
                quote=False,
            )

        return rendered_html

    except Exception:
        return html_content


def update_section_title(
    html_content: str,
    heading_tag: str,
    title_text: str,
    section_number: str,
) -> str:
    if (
        not isinstance(html_content, str)
        or not html_content.strip()
    ):
        return html_content

    was_html_encoded = (
        "&lt;" in html_content
        and "&gt;" in html_content
    )

    decoded_html = (
        unescape(html_content)
        if was_html_encoded
        else html_content
    )

    soup = BeautifulSoup(
        decoded_html,
        "html.parser",
    )

    title_heading = None

    for heading in soup.find_all(heading_tag):
        if title_text.lower() in heading.get_text(
            separator=" ",
            strip=True,
        ).lower():
            title_heading = heading
            break

    if title_heading is None:
        return html_content

    title_heading.string = (
        f"{section_number} \u00a0\u00a0 {title_text}"
    )

    rendered_html = str(soup)

    if was_html_encoded:
        return escape(
            rendered_html,
            quote=False,
        )

    return rendered_html

def update_optional_section_html(
    request_details,
    user,
) -> dict:

    header_5_json_row = (
        SarTemplateJsonData.objects.select_for_update()
        .filter(
            request=request_details,
            header_name="header_5",
            is_active=1,
        )
        .order_by("-created_date")
        .first()
    )

    header_5_data = (
        header_5_json_row.json_data
        if header_5_json_row
        and isinstance(header_5_json_row.json_data, dict)
        else {}
    )

    header_5_enabled = (
        header_5_data.get("is_enabled") is True
    )

    removed_headers = []
    renumbered_headers = []

    # ---------------------------------------------------------
    # 1. Remove header_5 HTML when disabled
    # ---------------------------------------------------------
    if not header_5_enabled:
        header_5_html_rows = (
            SarTemplateData.objects.select_for_update()
            .filter(
                request=request_details,
                header_name="header_5",
                is_active=1,
            )
            .order_by("-created_date")
        )

        for header_5_html_row in header_5_html_rows:
            SarTemplateDataHistory.objects.create(
                original_id=header_5_html_row.id,
                header_name=header_5_html_row.header_name,
                header_data=header_5_html_row.header_data,
                request_id=header_5_html_row.request_id,
                comment=header_5_html_row.comment,
                created_by_id=(
                    header_5_html_row.created_by_id
                ),
                original_created_date=(
                    header_5_html_row.created_date
                ),
                archived_by_id=user.id,
            )

            header_5_html_row.delete()

        if header_5_html_rows:
            removed_headers.append("header_5")

    # ---------------------------------------------------------
    # 2. Determine section numbers
    # ---------------------------------------------------------
    if header_5_enabled:
        support_team_number = "6"
        addendum_number = "7"
    else:
        support_team_number = "5"
        addendum_number = "6"

    # ---------------------------------------------------------
    # 3. Update support-team title
    # ---------------------------------------------------------
    support_team_row = (
        SarTemplateData.objects.select_for_update()
        .filter(
            request=request_details,
            header_name="header_support_team",
            is_active=1,
        )
        .order_by("-created_date")
        .first()
    )

    if support_team_row:
        updated_html = update_section_title(
            html_content=support_team_row.header_data,
            heading_tag="h2",
            title_text="Key Contact Details",
            section_number=support_team_number,
        )

        if updated_html != support_team_row.header_data:
            support_team_row.header_data = updated_html
            support_team_row.save(
                update_fields=["header_data"]
            )

            renumbered_headers.append(
                "header_support_team"
            )

    # ---------------------------------------------------------
    # 4. Update addendum section numbers
    # ---------------------------------------------------------
    addendum_row = (
        SarTemplateData.objects.select_for_update()
        .filter(
            request=request_details,
            header_name="addendum_header",
            is_active=1,
        )
        .order_by("-created_date")
        .first()
    )

    if addendum_row:
        updated_html = update_addendum_numbering(
            html_content=addendum_row.header_data,
            section_number=addendum_number,
        )

        if updated_html != addendum_row.header_data:
            addendum_row.header_data = updated_html
            addendum_row.save(
                update_fields=["header_data"]
            )

            renumbered_headers.append(
                "addendum_header"
            )

    return {
        "header_5_enabled": header_5_enabled,
        "removed_headers": removed_headers,
        "renumbered_headers": renumbered_headers,
    }
