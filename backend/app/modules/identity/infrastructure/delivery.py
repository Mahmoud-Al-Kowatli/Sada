"""Server-configured delivery gateway. Development/test mail stays in process."""

from collections import deque
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.shared.domain.exceptions import DomainError


class Gateway(Protocol):
    def send(self, channel: str, recipient: str, template: str, code: str) -> None: ...


class LocalGateway:
    def __init__(self) -> None:
        self.messages: deque[dict[str, str]] = deque(maxlen=50)

    def send(self, channel: str, recipient: str, template: str, code: str) -> None:
        self.messages.append(dict(channel=channel, recipient=recipient, template=template, code=code))


class ExternalGateway:
    def send(self, channel: str, recipient: str, template: str, code: str) -> None:
        settings = get_settings()
        if settings.delivery_url and settings.delivery_token:
            try:
                result = httpx.post(
                    settings.delivery_url,
                    headers={"Authorization": "Bearer " + settings.delivery_token},
                    json=dict(channel=channel, recipient=recipient, template=template, code=code),
                    timeout=5,
                )
                if result.is_success:
                    return
            except httpx.HTTPError:
                pass
        raise DomainError("DELIVERY_UNAVAILABLE", "خدمة إرسال الرموز غير متاحة")


local = LocalGateway()


def gateway() -> Gateway:
    settings = get_settings()
    if settings.environment == "production" or settings.delivery_url:
        return ExternalGateway()
    return local
