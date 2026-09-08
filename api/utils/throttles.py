from rest_framework.throttling import SimpleRateThrottle


class OTPRequestThrottle(SimpleRateThrottle):
    scope = "otp-request-per-minutes"

    def get_cache_key(self, request, *args, **kwargs):
        mobile_phone = request.data.get("mobile_phone")

        if not mobile_phone:
            return None

        return self.cache_format % {
            "scope": self.scope,
            "ident": mobile_phone,
        }
