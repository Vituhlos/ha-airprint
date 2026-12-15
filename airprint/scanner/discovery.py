"""Generate an explicit AirScan DNS-SD advertisement; never publish on import."""
import uuid
import unicodedata

SERVICE_TYPE = "_uscan._tcp"
SUPPORTED_FORMATS = {"image/jpeg", "image/png", "application/pdf"}


def advertisement(name, port, device_uuid, profile):
    """Return argv for Avahi; only a verified, listening service may be published."""
    if (not isinstance(name, str) or not name.strip() or len(name.encode("utf-8")) > 63
            or any(unicodedata.category(c).startswith("C") for c in name)
            or name.startswith("-")):
        raise ValueError("Invalid service name")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid scanner port")
    identifier = str(uuid.UUID(str(device_uuid)))
    if not profile.formats or not set(profile.formats) <= SUPPORTED_FORMATS:
        raise ValueError("Unsupported advertised formats")
    model = profile.model
    if not isinstance(model, str) or not model.strip() or len(model.encode("utf-8")) > 200 or any(
            unicodedata.category(c).startswith("C") for c in model):
        raise ValueError("Invalid scanner model")
    return ["/usr/bin/avahi-publish-service", "--", name, SERVICE_TYPE, str(port),
            "txtvers=1", "vers=2.0", "rs=eSCL", "ty="+model,
            "UUID="+identifier, "pdl="+",".join(profile.formats),
            "cs=color", "is=platen", "duplex=F"]
