"""The Play Store / App Store app signs in with tokens instead of cookies (phone apps don't keep the website's
cookies reliably). Wherever a view signs someone in, out, or refreshes their session, it sets the auth cookies;
for requests from the app (header "X-UniPact-Client: native") this middleware also returns the same tokens in
response headers, so every sign-in path works in the app without changes to the views."""

ACCESS_HEADER = 'X-UniPact-Access'
REFRESH_HEADER = 'X-UniPact-Refresh'
SIGNED_OUT_HEADER = 'X-UniPact-Signed-Out'
EXPOSED_HEADERS = (ACCESS_HEADER, REFRESH_HEADER, SIGNED_OUT_HEADER)


def is_native_client(request):
    return request.headers.get('X-UniPact-Client', '').lower() == 'native'


class NativeAppTokensMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not hasattr(response, 'auth_tokens') or not is_native_client(request):
            return response
        tokens = response.auth_tokens
        if tokens:
            response[ACCESS_HEADER] = tokens['access']
            response[REFRESH_HEADER] = tokens['refresh']
        else:
            response[SIGNED_OUT_HEADER] = '1'
        response['Cache-Control'] = 'no-store'
        return response
