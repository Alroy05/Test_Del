from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings

from app.constants import ERRORS
from app.models.requestor_team import RequestorTeam
from app.models.role import Role
from app.models.sar_template_data import SarTemplateData
from app.services import initialize_form_service
from app.services import sar_form_service, new_ca_workflow_service
from app.serializers.sar_form_serializers import PostSARJsonDataSerializer
from app.utils import check_user_access, get_user


class InitializeSarFormView(APIView):

    def get(self, request, sgp_id) -> Response:
        user, user_type, _ = get_user(request)
        if isinstance(user, Response):
            return user

        try:
            request_obj = RequestorTeam.objects.filter(sgp_id=sgp_id).first()
            if not request_obj:
                return Response(
                    {
                        "status": False,
                        "message": settings.ERRORS["invalid_request"],
                        "errors": settings.ERRORS["invalid_request"],
                        "display_message": True,
                        "data": [],
                    },
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            checkUserAccess = check_user_access(user, request_obj, True)
            if checkUserAccess:
                return Response(
                    {
                        "status": False,
                        "message": checkUserAccess,
                        "errors": checkUserAccess,
                        "display_message": True,
                        "data": [],
                    },
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            data = initialize_form_service.initialize_sar_sections(request_obj, user)
            return Response(
                {
                    "status": True,
                    "display_message": False,
                    "message": "SAR data fetched successfully",
                    "errors": [],
                    "data": data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "status": False,
                    "message": ERRORS["syntax_error_access"],
                    "errors": [str(e)],
                    "display_message": False,
                    "data": [],
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )


class GetSARJsonData(APIView):

    def get(self, request, sgp_id) -> Response:
        user, user_type, _ = get_user(request)

        if isinstance(user, Response):
            return user

        request_obj = RequestorTeam.objects.filter(
            sgp_id=sgp_id,
        ).first()

        if not request_obj:
            return Response(
                {
                    "status": False,
                    "message": ERRORS["invalid_request"],
                    "errors": ERRORS["invalid_request"],
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        checkUserAccess = check_user_access(
            user,
            request_obj,
            True,
        )

        if checkUserAccess:
            return Response(
                {
                    "status": False,
                    "message": checkUserAccess,
                    "errors": checkUserAccess,
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            data = sar_form_service.get_sar_form_context(
                request_details=request_obj,
                user=user,
            )

            return Response(
                {
                    "status": True,
                    "display_message": False,
                    "message": "SAR data fetched successfully",
                    "errors": [],
                    "data": data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:

            return Response(
                {
                    "status": False,
                    "message": ERRORS["syntax_error_access"],
                    "errors": [str(e)],
                    "display_message": False,
                    "data": {},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StoreSARJsonData(APIView):

    def post(self, request) -> Response:
        user, user_type, _ = get_user(request)

        if isinstance(user, Response):
            return user

        if user_type not in [
            Role.ROLE_TYPE_AU,
            Role.ROLE_TYPE_RQ,
            Role.ROLE_TYPE_TL,
        ]:
            return Response(
                {
                    "status": False,
                    "message": ERRORS.get("unauth_access", "Unauthorized access."),
                    "errors": ERRORS.get("unauth_access", "Unauthorized access."),
                    "display_message": True,
                    "data": [],
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PostSARJsonDataSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "status": False,
                    "message": "Invalid payload",
                    "errors": serializer.errors,
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated_data = serializer.validated_data

        sgp_id = validated_data.get("sgp_id")
        action = validated_data.get("action")

        request_obj = RequestorTeam.objects.filter(sgp_id=sgp_id).first()
        if not request_obj:
            return Response(
                {
                    "status": False,
                    "message": ERRORS["invalid_request"],
                    "errors": ERRORS["invalid_request"],
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        checkUserAccess = check_user_access(user, request_obj, True)
        if checkUserAccess:
            return Response(
                {
                    "status": False,
                    "message": checkUserAccess,
                    "errors": checkUserAccess,
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if action in [
            "send_to_sol_team",
            "send_to_lead",
            "save_as_draft",
        ]:
            allowed_roles = {
                Role.ROLE_TYPE_AU,
                Role.ROLE_TYPE_TL,
            }

            allowed_statuses = {
                RequestorTeam.STATUS_TESTER,
                RequestorTeam.STATUS_COMB_IPG_TEMPLATE_REVIEW,
            }

            allowed_sub_statuses = {
                RequestorTeam.SUB_STATUS_AI_COMPLETE,
                RequestorTeam.SUB_STATUS_AI_FAILED,
                RequestorTeam.SUB_STATUS_SECURITY_REVIEW,
            }

        elif action == "send_to_sec_res":
            allowed_roles = {
                Role.ROLE_TYPE_AU,
                Role.ROLE_TYPE_RQ,
            }

            allowed_statuses = {
                RequestorTeam.STATUS_TESTER,
            }

            allowed_sub_statuses = {
                RequestorTeam.SUB_STATUS_SOL_TEAM_REVIEW,
            }

        else:
            return Response(
                {
                    "status": False,
                    "message": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "errors": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if user_type not in allowed_roles:
            return Response(
                {
                    "status": False,
                    "message": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "errors": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if (
            request_obj.status not in allowed_statuses
            or request_obj.sub_status not in allowed_sub_statuses
        ):
            return Response(
                {
                    "status": False,
                    "message": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "errors": ERRORS.get(
                        "unauth_access",
                        "Unauthorized access.",
                    ),
                    "display_message": True,
                    "data": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            with transaction.atomic():
                if action in [
                    "send_to_sol_team",
                    "send_to_lead",
                ]:
                    new_ca_workflow_service.handle_security_submit(
                        request_obj=request_obj,
                        user=user,
                        submit_type=action,
                        security_comments=validated_data.get("comments"),
                    )

                elif action == "send_to_sec_res":
                    new_ca_workflow_service.handle_requestor_submit(
                        request_obj=request_obj,
                        user=user,
                        requestor_comments=validated_data.get("comments"),
                    )

                result = sar_form_service.save_sar_form_data(
                    request_details=request_obj,
                    data=validated_data,
                    user=user,
                )

            return Response(
                {
                    "status": True,
                    "display_message": False,
                    "message": "SAR data saved successfully",
                    "errors": [],
                    "data": result,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "status": False,
                    "message": ERRORS["syntax_error_access"],
                    "errors": [str(e)],
                    "display_message": False,
                    "data": {},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
