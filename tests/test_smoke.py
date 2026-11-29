import json

from django.test import RequestFactory

from config.api_urls import api_root


def test_api_root_returns_welcome_payload():
    request = RequestFactory().get("/")
    response = api_root(request)

    assert response.status_code == 200
    assert json.loads(response.content) == {
        "message": "Welcome to GitSpace API",
        "version": "v1",
    }
