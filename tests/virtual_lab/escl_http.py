"""Disposable HTTP adapter for the virtual eSCL service."""
from airprint.scanner.escl import EsclService, Profile
from airprint.scanner.http_adapter import make_http_server
from airprint.scanner import protocol
from tests.virtual_lab.device import VirtualScanner


def make_server(capture_override=None, *, profile=Profile(), bind="127.0.0.1"):
    def capture(cancel):
        scanner = VirtualScanner()
        image = protocol.scan(scanner.exchange, protocol.ScanSettings(300), job_id="00000042", cancelled=cancel.is_set, sleep=lambda _: None)
        assert not scanner.job and not scanner.session
        return image

    service = EsclService(capture_override or capture,profile=profile)
    return make_http_server(service,bind=bind,synthetic_network=True)
