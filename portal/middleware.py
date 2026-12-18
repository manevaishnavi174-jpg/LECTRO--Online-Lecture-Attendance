"""Keep the portal private when it is shared through a public tunnel.

With STUDENT_ONLY_PUBLIC=1, requests that arrive on a public address
(for example https://xxxx.trycloudflare.com) may only open the student pages:
the attendance form (/a/...), homework submission (/h/...) and static files.
Everything else (login, dashboard, admin) answers 404 on the public address.
Teachers manage the portal on this PC at http://127.0.0.1:8000 instead.
"""
from django.conf import settings
from django.http import HttpResponseNotFound

LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1", "testserver"}
STUDENT_PREFIXES = ("/a/", "/h/", "/static/", "/sw.js")


class StudentOnlyOnPublicAddress:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "STUDENT_ONLY_PUBLIC", False):
            host = request.get_host().split(":")[0].lower()
            if host not in LOCAL_HOSTS and not request.path.startswith(STUDENT_PREFIXES):
                return HttpResponseNotFound("Not found")
        return self.get_response(request)
