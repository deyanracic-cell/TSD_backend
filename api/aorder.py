import json
import logging
import requests
from django.conf import settings
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework import authentication, permissions


logger = logging.getLogger(__name__)


class Aorder(viewsets.ViewSet):
    authentication_classes = (authentication.SessionAuthentication,)
    permission_classes = (permissions.AllowAny,)

    root_url = settings.AORDER_ROOT_URL
    httpheaders = {"content-type": "application/json"}

    def get(self, request):
        r = requests.get(
            self.root_url + request.path.replace("/aorder", ""),
            params=request.query_params,
            headers=self.httpheaders,
        )
        return Response(r.json())

    def post(self, request):
        r = requests.post(
            self.root_url + request.path,
            data=json.dumps(request.data),
            headers=self.httpheaders,
        )
        return Response(r.json())
