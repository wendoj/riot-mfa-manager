"""ExampleAdapter — a template for writing a new service adapter.

Copy this file, rename the class and `name`, declare the capabilities your
service supports, and implement the matching methods. Declaring a capability
without its methods fails the contract test.

An adapter:
  - never imports Qt and never touches the vault,
  - returns a CaptureResult (and optional SessionData) from a capture,
  - surfaces CAPTCHA/MFA to the user instead of defeating it (R4.9),
"""

from __future__ import annotations

from core.errors import CaptureError

from ..adapter import Capability, CaptureResult


class ExampleAdapter:
    name = "example"
    capabilities = {Capability.CAPTURE_SECRET}

    def login_and_capture_secret(self, ctx) -> CaptureResult:
        # A template ships with no real service to automate, so it declines.
        raise CaptureError(
            "The example adapter is a template; implement login_and_capture_secret "
            "for your service."
        )


ADAPTER = ExampleAdapter()
