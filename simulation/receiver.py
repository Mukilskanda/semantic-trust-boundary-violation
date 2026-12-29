"""Receiver-side hold and corroboration lifecycle for V2X events."""

from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from uuid import uuid4

from simulation.llm_dispatcher import llm_dispatcher


@dataclass(frozen=True)
class Request:
    request_id: str
    event: str
    site: tuple
    issued_ms: float
    deadline_ms: float


class Receiver:
    """The request transport and evidence verifier belong to the receiver.

    The verifier must obtain a new trust decision from authenticated, independent
    observations for this exact request. Never pass sender-supplied decisions.
    """

    def __init__(self, send_request, verify, timeout_ms=5000):
        if not isfinite(timeout_ms) or timeout_ms <= 0:
            raise ValueError("Invalid corroboration timeout")
        self.send_request = send_request
        self.verify = verify
        self.timeout_ms = timeout_ms
        self.pending = {}

    def receive(self, decision, scene, *, site, now_ms, ego_speed=None, on_registered=None):
        if not isfinite(now_ms):
            raise ValueError("Invalid receiver time")
        result = llm_dispatcher(decision, scene, ego_speed)
        if result["decision"] != "REQUEST_CORROBORATION":
            return result
        event = scene.get("event")
        if not isinstance(event, str) or not event:
            return {"decision": "IGNORE", "reason": "MISSING_EVENT"}
        request = Request(uuid4().hex, event, tuple(site), now_ms, now_ms + self.timeout_ms)
        self.pending[request.request_id] = (request, deepcopy(scene), ego_speed)
        try:
            if on_registered is not None:
                on_registered(request.request_id)
            self.send_request(request)
        except Exception:
            self.pending.pop(request.request_id, None)
            raise
        return {**result, "request_id": request.request_id}

    def expire(self, now_ms):
        expired = [k for k, (r, _, _) in self.pending.items() if now_ms >= r.deadline_ms]
        for key in expired:
            del self.pending[key]
        return expired

    def respond(self, request_id, observation, *, now_ms):
        pending = self.pending.get(request_id)
        if pending is None:
            return {"decision": "IGNORE", "reason": "UNKNOWN_REQUEST"}
        request, scene, speed = pending
        if not isfinite(now_ms) or now_ms <= request.issued_ms:
            return {"decision": "HOLD", "reason": "INVALID_RESPONSE_TIME"}
        if now_ms >= request.deadline_ms:  # the plan specifies expiry at the boundary
            del self.pending[request_id]
            return {"decision": "IGNORE", "reason": "EXPIRED"}
        verified = self.verify(request, observation, now_ms)
        if verified is None or verified.trust_level.value == "CAUTION":
            return {"decision": "HOLD", "reason": "AWAITING_CORROBORATION"}
        if self.pending.pop(request_id, None) is None:
            return {"decision": "IGNORE", "reason": "UNKNOWN_REQUEST"}
        response = llm_dispatcher(verified, scene, speed)
        evidence = getattr(verified, "details", {}).get("corroboration")
        if evidence is not None:
            response["corroboration"] = evidence
        return response
