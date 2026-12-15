"""Time-limited, explicit physical MacBook AirScan interoperability trial."""
import argparse
import signal
import threading
import time
import re
import xml.etree.ElementTree as ET
from airprint.scanner.escl import EsclService, validate_settings, SCAN, PWG
from airprint.scanner.hardware import MG3050_PROFILE, make_capture
from airprint.scanner.http_adapter import make_http_server


def describe_rejection(payload):
    """Report only scan settings, never document names, identifiers or raw XML."""
    try:
        validate_settings(payload,MG3050_PROFILE)
    except (ValueError, ET.ParseError) as exc:
        # Parser errors can include input text; report only the exception class.
        print("Rejected settings:",type(exc).__name__,flush=True)
    try:
        raw=payload.decode("utf-8")
        if "<!" in raw or bytes([0]) in payload:
            return
        root=ET.fromstring(raw)
    except (ValueError, ET.ParseError):
        return
    numeric={"Width","Height","XOffset","YOffset","XResolution","YResolution",
             "CompressionFactor","Brightness","Contrast","Threshold","Gamma"}
    enums={"Version","InputSource","ColorMode","DocumentFormat","DocumentFormatExt",
           "ContentRegionUnits","Intent","Duplex","ScanMode","ImageProcessing"}
    for index,node in enumerate(root.iter()):
        if index>=48:
            break
        namespace,_,name=node.tag.rpartition("}")
        name=name if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}",name) else "unknown"
        prefix="scan" if namespace=="{"+SCAN else "pwg" if namespace=="{"+PWG else "other"
        val=(node.text or "").strip()
        if name in numeric and re.fullmatch(r"-?[0-9]{1,9}",val):
            detail=val
        elif name in enums and re.fullmatch(r"[A-Za-z0-9./:_-]{1,50}",val):
            detail=val
        else:
            detail="(omitted)" if val else ""
        print("SETTING",prefix+":"+name,detail,flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",required=True)
    parser.add_argument("--bind",required=True)
    parser.add_argument("--client",required=True)
    parser.add_argument("--journal",required=True)
    parser.add_argument("--port",type=int,required=True)
    parser.add_argument("--confirmed-test",action="store_true",required=True)
    args=parser.parse_args()
    capture=make_capture(args.host,args.journal,"canon_mg3050",diagnostic=lambda stage: print("WORKER_STAGE",stage,flush=True))
    if capture.requires_recovery:
        raise RuntimeError("Scanner requires recovery")
    service=EsclService(capture,profile=MG3050_PROFILE,report_jobs=True)
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_:stop.set())

    def observe(method,operation,status):
        with service.lock:
            state = service.job["state"] if service.job else "none"
        print(method,operation,status,"job="+state,"recovery="+str(capture.requires_recovery),flush=True)

    with make_http_server(service,bind=args.bind,port=args.port,
                          allowed_client=args.client,wait_document=46,observe=observe,rejected_settings=describe_rejection) as server:
        server.timeout=0.5
        end=time.monotonic()+1200
        print("MAC_LAB_READY",server.server_port,flush=True)
        while not stop.is_set() and time.monotonic()<end:
            server.handle_request()
        # A document already being acquired gets its bounded completion time.
        with service.lock:
            job=service.job
            service.closed=True
        if job is not None:
            job["done"].wait(50)
    print("MAC_LAB_STOPPED",flush=True)


if __name__=="__main__":
    main()
