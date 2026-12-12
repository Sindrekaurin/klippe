class FrameAncestorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["Content-Security-Policy"] = (
            "frame-ancestors 'self' https://grefur.com "
            "https://www.grefur.com http://localhost:3000"
        )
        return response
