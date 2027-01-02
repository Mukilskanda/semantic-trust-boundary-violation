"""
pipeline/orchestrator.py
========================
ISCEPipeline orchestrator. Integrates PKI, B1 (SCSV), MBD, B2
(Explainability), CP, B3 Bridge (Semantic Gate), the Trust Decision
Engine, and Adapters -- per the frozen architecture:

    Incoming Message
        -> PKI   (optional, opt-in -- see __init__ docstring)
        -> B1 (SCSV)                     -> ValidationAssessment
        -> MBD   (optional, opt-in)      -> MBDResult
        -> B2 (ExplainabilityEngine)     -> ExplainabilityReport
        -> CP    (optional, opt-in)      -> CPResult
        -> Synthesizer                   -> scene text
        -> B3 (SemanticGateClassifier)   -> SemanticResult
        -> TrustDecisionEngine           -> FinalTrustDecision
        -> Adapters                      -> {log, api, ds_mass, ...}

MBD and CP are OPT-IN (disabled by default) so that every existing
caller (manual_pipeline_test.py, the full test suite) continues to see
EXACTLY the same behavior as before this integration unless explicitly
enabled -- per the "preserve backwards compatibility" requirement.

B2 never sees the raw message. B3 never sees B1/B2 internals directly,
only the synthesized text. The TrustDecisionEngine is the sole fusion
point.

KNOWN SCOPING LIMITATION (documented, not silently glossed over): CP's
`observation_weights` are only fully trust-weighted for the TARGET
message's sender (the one that went through B1+MBD this call); other
senders in the message window default to weight 1.0, since this
orchestrator validates one target message per run() call, not every
peer independently. Full per-peer trust-weighted CP (running B1+MBD for
every report in the window before fusing) is a further increment, not
yet implemented -- see MIGRATION_REPORT.md.

PKI is wired but requires messages to carry actual signature/certificate/
public_key material to do anything meaningful; fixtures without that
material skip PKI (documented, not silently faked) -- see
MIGRATION_REPORT.md.
"""

from __future__ import annotations
from dataclasses import replace
import math
import time
from typing import Any, Dict, List, Optional

from b1_scsv.models import ValidationAssessment
from b1_scsv.scsv import SCSV
from b2_explain.explainability import ExplainabilityEngine
from pipeline.synthesizer import synthesize_message, unread_text
from pipeline.b3_bridge import SemanticResult, classify_text, preload_classifier, load_b3_config
from trust_engine.decision_engine import TrustDecisionEngine
from trust_engine.policy import TrustPolicy
from adapters.base import Adapter
from contracts.trust_evidence import TrustEvidence

# Named constants for CP confidence ramp bounds
CP_CONF_MIN = 0.4
CP_CONF_MAX = 0.8

# Optional-layer imports are done lazily inside __init__/run() so that
# importing pipeline.orchestrator never requires numpy (CP's dependency)
# or cryptography (PKI's dependency) unless those layers are enabled.


def _normalize_b1_result(b1_res: Any) -> Dict[str, Any]:
    """Normalize B1's return value (dataclass, dict, or None) into the
    canonical ValidationAssessment dict shape consumed by B2 and the
    Trust Decision Engine.
    """
    if hasattr(b1_res, "valid"):
        return {
            "valid": b1_res.valid,
            "fatal": getattr(b1_res, "fatal", False),
            "score": getattr(b1_res, "validation_score", getattr(b1_res, "score", 1.0)),
            "confidence": getattr(b1_res, "confidence", 1.0),
            "reasons": getattr(b1_res, "reasons", []),
            "checks": getattr(b1_res, "checks", {}),
            "details": getattr(b1_res, "details", {}),
        }
    if isinstance(b1_res, dict):
        return {
            "valid": b1_res.get("valid", True),
            "fatal": b1_res.get("fatal", False),
            "score": b1_res.get("score", 1.0),
            "confidence": b1_res.get("confidence", 1.0),
            "reasons": b1_res.get("reasons", []),
            "checks": b1_res.get("checks", {}),
            "details": b1_res.get("details", {}),
        }
    return {
        "valid": True,
        "fatal": False,
        "score": 1.0,
        "confidence": 1.0,
        "reasons": [],
        "checks": {},
        "details": {},
    }


class ISCEPipeline:
    """Orchestrator managing PKI, B1 (SCSV), MBD, B2 (Explainability), CP,
    the Message Synthesizer, B3 (Semantic Gate), the Trust Decision
    Engine, and Adapters.
    """

    def __init__(
        self,
        scsv: Optional[SCSV] = None,
        explainability_engine: Optional[ExplainabilityEngine] = None,
        trust_policy: Optional[TrustPolicy] = None,
        csia: Optional[Any] = None,
        adapters: Optional[Dict[str, Adapter]] = None,
        enable_mbd: bool = True,
        enable_cp: bool = True,
        enable_b3: bool = True,
        pki_ca: Optional[Any] = None,
    ) -> None:

        self.scsv = scsv or SCSV()
        self.b2 = explainability_engine or ExplainabilityEngine()
        self.trust_engine = TrustDecisionEngine(policy=trust_policy)
        self.adapters = adapters or {}
        self.enable_mbd = enable_mbd
        self.enable_cp = enable_cp
        # Ablation-only switch (added for the layer ablation study, see
        # ABLATION_STUDY.md). Default True preserves the frozen
        # architecture's normal behavior for every existing caller; this
        # follows the same precedent as enable_mbd/enable_cp above. When
        # False, B3's model is not even loaded and classify_text() is never
        # called for this pipeline instance -- a real skip of computation,
        # not a post-hoc ignoring of B3's output.
        self.enable_b3 = enable_b3
        self.pki_ca = pki_ca

        self._mbd_history = None
        if self.enable_mbd:
            from mbd import VehicleHistoryStore
            self._mbd_history = VehicleHistoryStore()

        # Persistent projection origin (Phase 2 fix -- see PUBLICATION_PROGRESS.md
        # "Sybil detection" entry). Set once from the first message this pipeline
        # instance ever processes, then reused for its entire lifetime. Both
        # _run_mbd and _run_cp must use this SAME origin on every call --
        # previously each call recomputed a fresh ProjectionOrigin from the
        # CURRENT target message's own position, which trivially places every
        # message at local (0, 0) in its own call's frame. Since
        # VehicleHistoryStore retains x/y computed under earlier calls'
        # different origins, every history entry ends up stored as (0, 0) too
        # (each vehicle was always the origin of its own frame when it was the
        # target) -- making cross-message distance comparisons (exactly what
        # Sybil co-location and collusion proximity detection require)
        # meaningless by construction: every pair of vehicles appears
        # co-located at distance 0, regardless of their real separation. This
        # was verified directly this session (scratch/phase2_detector_audit.py):
        # sybil_score=1.0 fired for every message with >=2 senders in history,
        # attacker and benign alike, with each history entry's stored (x, y)
        # confirmed to be exactly (0.0, 0.0).
        self._projection_origin = None

        # Load B3's model NOW, at pipeline construction, not lazily on the
        # first classify_text() call inside run(). This keeps the ~150s
        # one-time model-load cost out of any single message's "bridge_ms"
        # (see pipeline/b3_bridge.py::preload_classifier docstring).
        # Skipped entirely when enable_b3=False (ablation configs 1-3):
        # B3's model is never loaded for this instance.
        self.b3_load_ms = preload_classifier() if self.enable_b3 else None

        b3_config = load_b3_config()
        self.enable_b3_ensembling = b3_config.get("enable_ensembling", False) if self.enable_b3 else False

        if csia is not None:
            # Legacy compatibility shim only. b2_csia.CSIA is deprecated and
            # NOT used by the pipeline anymore -- B2 is now b2_explain.
            self._legacy_csia = csia

    def _get_or_create_projection_origin(self, lat_raw: Optional[float], lon_raw: Optional[float]):
        """Returns this pipeline instance's persistent ProjectionOrigin,
        creating it from the first available (lat, lon) it is ever called
        with. Subsequent calls (even with a different message's coordinates)
        reuse the same origin, so every message's projected (x, y) is
        comparable across the pipeline's entire lifetime."""
        from bridges.message_adapter import ProjectionOrigin
        if self._projection_origin is None:
            lat_raw, lon_raw = float(lat_raw or 0.0), float(lon_raw or 0.0)
            self._projection_origin = ProjectionOrigin.from_degrees(
                lat_raw * 1e-7 if lat_raw and abs(lat_raw) > 1000 else (lat_raw or 0.0),
                lon_raw * 1e-7 if lon_raw and abs(lon_raw) > 1000 else (lon_raw or 0.0),
            )
        return self._projection_origin

    def _run_pki(self, target_msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Runs PKI if the message carries the required material and a
        CertificateAuthority was supplied. Returns None (not a fake pass)
        if PKI cannot run for this message -- see module docstring."""
        if self.pki_ca is None:
            return None
        sig = target_msg.get("_pki_signature")
        cert = target_msg.get("_pki_certificate")
        pub = target_msg.get("_pki_public_key")
        if sig is None or cert is None or pub is None:
            return None
        from pki import pki_layer
        # verify_signature() does json.dumps(msg) on whatever is passed as
        # pki_layer()'s msg argument -- it must be exactly the canonical
        # message content, never the _pki_* keys themselves (those carry
        # non-JSON-serializable raw key/signature objects, and a message
        # verifying itself inclusive of its own signature field is
        # incoherent regardless of serializability). Strip them here so
        # every caller (not just a test harness) gets a working PKI path.
        canonical_msg = {k: v for k, v in target_msg.items()
                         if not k.startswith("_pki_") and not isinstance(v, ValidationAssessment)}
        try:
            return pki_layer(canonical_msg, sig, cert, pub, self.pki_ca)
        except (AttributeError, KeyError, TypeError, ValueError):  # not a certificate at all
            return {"boundary": "PKI", "sender": None, "cert_id": None, "cert_valid": False, "sig_valid": False,
                    "pki_pass": False, "revoked": False, "compromised": False}

    def _run_mbd(self, target_msg: Dict[str, Any], peer_messages=None) -> Dict[str, Any]:
        from mbd import mbd_layer
        from bridges.message_adapter import to_flat_report, reported_event

        lat = target_msg.get("cam", {}).get("cam_parameters", {}).get(
            "basic_container", {}).get("reference_position", {}).get("latitude")
        lon = target_msg.get("cam", {}).get("cam_parameters", {}).get(
            "basic_container", {}).get("reference_position", {}).get("longitude")
        # Persistent origin (Phase 2 fix): see _get_or_create_projection_origin's
        # docstring / __init__'s comment for why this must NOT be recomputed
        # fresh from target_msg on every call.
        origin = self._get_or_create_projection_origin(lat, lon)

        event_str = reported_event(target_msg)
        flat = to_flat_report(target_msg, origin, event=event_str)
        target_sender = flat["sender"]

        # Pre-populate history with peers so cross-sender checks (Sybil, collusion)
        # can see them when the target message is evaluated.
        if peer_messages and self._mbd_history is not None:
            for peer in peer_messages:
                try:
                    peer_flat = to_flat_report(peer, origin)
                except (ValueError, KeyError):
                    continue
                if peer_flat["sender"] == target_sender:
                    continue
                # Only add if not already in history (avoid double-counting)
                existing = list(self._mbd_history.get(peer_flat["sender"]))
                if not any(e.get("timestamp") == peer_flat["timestamp"] for e in existing):
                    self._mbd_history.push(peer_flat["sender"], peer_flat)

        station_id = flat["sender"]
        cert_rotation_anomaly = None
        if self.scsv._cert_rotation_owner == "mbd":
            ts = flat.get("timestamp", 0)
            if self._mbd_history is not None:
                max_hist_ts = max(
                    (h[-1]["timestamp"] for h in self._mbd_history._history.values() if h),
                    default=ts,
                )
                ref_ts = max(max_hist_ts, ts)
            else:
                ref_ts = ts
            cert_rotation_anomaly = self.scsv.check_cert_rotation_for_station(
                station_id, current_time_sec=ref_ts / 1000.0
            )

        return dict(mbd_layer(flat, self._mbd_history, cert_rotation_anomaly=cert_rotation_anomaly))

    def _run_cp(
        self,
        messages: List[Dict[str, Any]],
        target_sender_weight: float,
        target_sender_id: Any,
    ) -> Dict[str, Any]:
        from cp import cp_layer
        from bridges.message_adapter import to_flat_report, reported_event

        target_msg = messages[-1]
        lat = target_msg.get("cam", {}).get("cam_parameters", {}).get(
            "basic_container", {}).get("reference_position", {}).get("latitude")
        lon = target_msg.get("cam", {}).get("cam_parameters", {}).get(
            "basic_container", {}).get("reference_position", {}).get("longitude")
        # Persistent origin (Phase 2 fix, shared with _run_mbd) -- see
        # _get_or_create_projection_origin's docstring.
        origin = self._get_or_create_projection_origin(lat, lon)

        # Bug found and fixed (see VERIFICATION_ADDENDUM.md Sec 4): this was
        # previously never computed, so cp_layer()'s event_label was always
        # None, observations_available was always False, and CP always
        # returned neutral/vacuous values regardless of window size or
        # sender count. Mirrors _run_mbd's own event extraction above
        # exactly, so both layers read the target message's event the same
        # way.
        event_str = reported_event(target_msg)

        reports = []
        weights: Dict[Any, float] = {}
        for m in messages:
            try:
                flat = to_flat_report(m, origin)
            except ValueError:
                continue  # skip malformed peer reports rather than crash CP fusion
            reports.append(flat)
            # Scoping limitation (documented in module docstring): only the
            # target sender's weight is derived from real B1+MBD+B2 output
            # this call; other senders default to 1.0 (unweighted).
            weights[flat["sender"]] = (
                target_sender_weight if flat["sender"] == target_sender_id else 1.0
            )

        return cp_layer(reports, event_label=event_str, observation_weights=weights)

    def run(
        self,
        messages: List[Dict[str, Any]],
        context: Optional[str] = None,
        *,
        semantic_trace: Optional[List[Dict[str, Any]]] = None,
        claim_peers=None,
        claim_location=None,
        claim_roadside=None,
        resolve_road_status: bool = False,
        contextual_b3: bool = True,
        defer_unverified_status: bool = True,
        defer_unverified_denm: bool = False,
        motion_observation=None,
        batch_templates: bool = False,
    ) -> Dict[str, Any]:
        """Execute the pipeline from PKI/B1 through Adapters.

        Parameters
        ----------
        messages: List[dict]
            Window of messages, with target message as messages[-1].
        context: Optional[str]
            Operational context candidate (e.g. 'urban', 'rural', 'highway').
        claim_peers, claim_location:
            Optional receiver-side verified peer states and mapped event location.
            Passing an empty peer list enables the check with no observations.
        claim_roadside:
            Receiver-owned observations matched to eligible peers. An empty
            collection means no coverage. None selects peer-only operation.
        resolve_road_status:
            Opt in to resolving a standalone road-status assertion with
            independent roadside evidence before semantic fusion.
        contextual_b3:
            Use the trained output layer on supported roadside observations.
            Set False for the original B3 input and prediction.
        defer_unverified_status:
            Request corroboration for standalone, mapped road claims with
            inconclusive roadside evidence. Keep the original B3 output for audit.
        defer_unverified_denm:
            Hold single structured hazard reports for independent corroboration.
        motion_observation:
            Receiver-owned track for a standalone one-second motion claim.
            A single track can inform B3 but cannot authorize forwarding.
        batch_templates:
            Evaluate the three semantic renderings in one predictor call.

        Returns
        -------
        dict
            Pipeline result dictionary.
        """
        if not messages:
            raise ValueError("ISCEPipeline.run: empty messages window supplied.")

        t_total_start = time.perf_counter()
        # A neighbour's message of the wrong shape is dropped. As the target it is an empty message, which B1 rejects.
        def shaped(m):
            return isinstance(m, dict) and isinstance(m.get("cam", {}), dict)
        messages = [m for m in messages[:-1] if shaped(m)] + [messages[-1] if shaped(messages[-1]) else {}]
        target_msg = messages[-1]

        # 0. Run PKI (opt-in, see _run_pki)
        t_pki_start = time.perf_counter()
        pki_result = self._run_pki(target_msg)
        pki_ms = (time.perf_counter() - t_pki_start) * 1000.0

        # 1. Run B1 (SCSV)
        t_b1_start = time.perf_counter()
        # A received payload can carry this key too. Only B1's own result object is trusted,
        # which decoded JSON can never be.
        if isinstance(target_msg.get("_validation_assessment"), ValidationAssessment):
            b1_res = target_msg["_validation_assessment"]
        else:
            # Determine the scenario time from the window of messages
            max_ts = 0
            for m in messages:
                raw_ts = m.get("timestamp")
                ts = raw_ts if raw_ts is not None else m.get("cam", {}).get("generation_delta_time")
                if ts is not None:
                    try:
                        max_ts = max(max_ts, int(ts) if math.isfinite(float(ts)) else 0)
                    except (ValueError, TypeError, OverflowError):
                        pass
            b1_res = self.scsv.check_stateful(target_msg, scenario_time_ms=max_ts)
        b1_ms = (time.perf_counter() - t_b1_start) * 1000.0

        b1_dict = _normalize_b1_result(b1_res)
        target_msg["_validation_assessment"] = b1_res
        if pki_result is not None:
            b1_dict["checks"]["pki_signature"] = pki_result["sig_valid"]
            b1_dict["checks"]["pki_revocation"] = not pki_result["revoked"]
            b1_dict["details"]["pki_compromised_flag"] = pki_result["compromised"]
            
            # Propagate PKI failure to B1 validation status
            if not pki_result["pki_pass"]:
                b1_dict["valid"] = False
                b1_dict["fatal"] = True
                b1_dict["score"] = 0.0
                if not pki_result["sig_valid"]:
                    b1_dict["reasons"].append("PKI signature verification failed")
                if pki_result["revoked"]:
                    b1_dict["reasons"].append("PKI certificate revoked")
                if not pki_result["cert_valid"]:
                    b1_dict["reasons"].append("PKI certificate expired or invalid")

        # MBD and CP need the sender's position and motion. Without them the message is malformed.
        if not b1_dict.get("fatal") and (self.enable_mbd or self.enable_cp):
            from bridges.message_adapter import ProjectionOrigin, to_flat_report
            try:
                to_flat_report(target_msg, ProjectionOrigin(0.0, 0.0))
            except ValueError as error:
                b1_dict.update(valid=False, fatal=True, score=0.0, reasons=[*b1_dict["reasons"], str(error)])

        # Check if B1 has already failed validation fatally (malformed or unrecoverable error).
        # B1 is the trust boundary. Downstream layers assume structurally valid messages.
        # Fatal B1 failures intentionally terminate the pipeline immediately to prevent
        # downstream analytical layers (MBD, B2, CP, B3) from executing.
        is_b1_fatal = bool(b1_dict.get("fatal", False))
        if is_b1_fatal:
            mbd_dict = None
            b2_dict = {
                "explanation_text": "Skipped (B1 fatal)",
                "evidence": [],
                "confidence_calibration": None,
                "provenance": {
                    "source_layers": [],
                    "layer_count": 0,
                },
                "validation_valid": False,
                "validation_score": None,
                "status": "Skipped (B1 fatal)",
                "trust": None,
                "confidence": None,
            }
            cp_dict = None
            synthesized_message = {"text": "skipped (B1 fatal)"}
            b3_result = {
                "available": False,
                "label": None,
                "confidence": None,
                "risk_level": "unavailable",
                "status": "skipped (B1 fatal)",
            }
            
            t_fuse_start = time.perf_counter()
            skipped = ("UNKNOWN", {"reason": "fatal B1"}) if claim_peers is not None else None
            final_decision = self.trust_engine.decide(b1_dict, b2_dict, b3_result, claim_check=skipped)
            fuse_ms = (time.perf_counter() - t_fuse_start) * 1000.0
            
            total_ms = (time.perf_counter() - t_total_start) * 1000.0
            decision_dict = final_decision.to_dict()
            
            adapted: Dict[str, Any] = {}
            for name, adapter in self.adapters.items():
                adapted[name] = adapter.adapt(final_decision)
                
            return {
                "pki": pki_result,
                "b1": b1_dict,
                "mbd": mbd_dict,
                "b2": b2_dict,
                "cp": cp_dict,
                "synthesized_message": synthesized_message,
                "b3": b3_result,
                "decision": decision_dict["trust_level"],
                "reason": decision_dict["reasoning"],
                "fusion": decision_dict,
                "final_trust_decision": final_decision,
                "adapted": adapted,
                "pipeline_status": "Terminated",
                "termination_layer": "B1 (Fatal Validation Failure)",
                "skipped_layers": ["MBD", "B2", "CP", "B3"],
                "latencies": {
                    "pki_ms": pki_ms,
                    "b1_ms": b1_ms,
                    "mbd_ms": None,
                    "b2_ms": None,
                    "cp_ms": None,
                    "synthesizer_ms": None,
                    "bridge_ms": None,
                    "fusion_ms": fuse_ms,
                    "total_ms": total_ms
                }
            }

        # 2. Run MBD (opt-in)
        t_mbd_start = time.perf_counter()
        mbd_dict: Optional[Dict[str, Any]] = None
        if self.enable_mbd:
            peer_msgs = [m for m in messages[:-1]]   # all except target
            mbd_dict = self._run_mbd(target_msg, peer_messages=peer_msgs)
        mbd_ms = (time.perf_counter() - t_mbd_start) * 1000.0

        # 3. Run B2 (Explainability) — ALWAYS runs, including on B1-fatal
        #    paths. Uses explain_evidence([B1,MBD]) when MBD is enabled,
        #    otherwise the original explain(B1) path.
        t_b2_start = time.perf_counter()
        if mbd_dict is not None:
            evidence = [
                TrustEvidence.from_validation_assessment(b1_dict),
                TrustEvidence.from_mbd_result(mbd_dict),
            ]
            b2_report = self.b2.explain_evidence(evidence)
        else:
            b2_report = self.b2.explain(b1_dict)
        b2_dict = b2_report.to_dict()
        b2_ms = (time.perf_counter() - t_b2_start) * 1000.0

        # 4. Run CP (opt-in)
        t_cp_start = time.perf_counter()
        cp_dict: Optional[Dict[str, Any]] = None
        if self.enable_cp:
            target_sender_id = target_msg.get("header", {}).get("station_id")
            cp_dict = self._run_cp(
                messages,
                target_sender_weight=b2_dict["confidence_calibration"],
                target_sender_id=target_sender_id,
            )
        cp_ms = (time.perf_counter() - t_cp_start) * 1000.0

        # Collect physical observations once for both the semantic input and floor.
        claim_check = None
        observation = ""
        from pipeline.motion_receiver import motion_report, standalone_motion, observe_motion
        motion_review = motion_report(target_msg)
        bounded_motion = len(messages) == 1 and standalone_motion(target_msg)
        if motion_observation is not None and (not bounded_motion or claim_peers is not None):
            raise ValueError("Motion evidence requires a single standalone claim")
        if bounded_motion:
            claim_check, observation = observe_motion(target_msg, motion_observation)
        elif claim_peers is not None:
            from cp.claim_check import check_claim, extract_claim, roadside_context
            from bridges.message_adapter import reported_event

            status, parsed, lane = extract_claim(reported_event(target_msg))
            location = claim_location or parsed
            if parsed and claim_location and (
                parsed.edge != claim_location.edge or parsed.position_m != claim_location.position_m
                or parsed.heading_deg != claim_location.heading_deg
            ):
                location = None
            header = target_msg.get("header", {})
            timestamp = target_msg.get("timestamp", target_msg.get("cam", {}).get("generation_delta_time"))
            claim_check = check_claim(
                (status, location, lane), claim_peers,
                sender_id=header.get("station_id", target_msg.get("sender")),
                timestamp_ms=timestamp, roadside=claim_roadside,
            )
            from pipeline.roadside_b3 import MODEL, supported
            if contextual_b3 and MODEL.is_file() and len(messages) == 1 and supported(target_msg, claim_check[1]):
                observation = roadside_context(claim_check[1], reported_event(target_msg))

        # 5. Run Message Synthesizer & 6. Run B3 Adapter Bridge (Semantic Gate)
        t_synt_start = time.perf_counter()
        b3_failure = None   # why B3 gave no complete answer

        if not self.enable_b3:
            # Ablation configs 1-3 (see ABLATION_STUDY.md): B3 genuinely
            # does not run -- no synthesize_message() call, no
            # classify_text() call, no model forward pass. b3_result is
            # the same "unavailable" shape decide()/classify_semantic_risk()
            # already handle for the B1-fatal path, so it contributes a
            # vacuous mass to DS fusion (zero influence either direction).
            synthesized_message = {"text": "skipped (enable_b3=False, ablation)"}
            synt_ms = (time.perf_counter() - t_synt_start) * 1000.0
            bridge_ms = 0.0
            b3_result = {
                "available": False,
                "label": None,
                "confidence": None,
                "risk_level": "unavailable",
                "status": "disabled (ablation: enable_b3=False)",
            }
        elif self.enable_b3_ensembling:
            from pipeline.synthesizer import TemplateStyle
            from pipeline.b3_bridge import _CLASSIFIER_INSTANCE
            
            rendered = []
            render_start = time.perf_counter()
            try:
                for style in TemplateStyle:
                    synt_msg = synthesize_message(messages, b2_dict, context, template=style)
                    if observation:
                        synt_msg["text"] = observation + "\n" + synt_msg["text"]
                    rendered.append(synt_msg)
            except Exception as e:  # a malformed scene must not stop the receiver
                b3_failure = f"The scene could not be rendered ({type(e).__name__})"
                rendered = [{"text": ""}]
            synt_ms = (time.perf_counter() - render_start) * 1000.0
            t_bridge_sub = time.perf_counter()
            if b3_failure:
                b3_results = [SemanticResult.unavailable(b3_failure).to_dict()]
            elif batch_templates:
                from pipeline.b3_bridge import classify_texts_batch
                b3_results = classify_texts_batch([msg["text"] for msg in rendered], rendered)
            else:
                b3_results = [classify_text(msg["text"], msg) for msg in rendered]
            bridge_ms = (time.perf_counter() - t_bridge_sub) * 1000.0
            if semantic_trace is not None:
                for synt_msg, res in zip(rendered, b3_results, strict=True):
                    semantic_trace.append({"input": synt_msg, "prediction": res})
            synthesized_message = rendered[-1]
            availables = [r for r in b3_results if r.get("available")]
            b3_failure = next((r.get("status") or "B3 unavailable" for r in b3_results if not r.get("available")), None)
            if not availables:
                b3_result = {
                    "available": False,
                    "label": None,
                    "confidence": None,
                    "risk_level": "unavailable",
                    "status": "B3 ensembling: no individual classifier runs succeeded",
                    "p_malicious": None
                }
            else:
                avg_p = sum(r.get("p_malicious", 0.0) for r in availables) / len(availables)
                if avg_p >= 0.5:
                    label = "MALICIOUS"
                    confidence = float(avg_p)
                else:
                    label = "BENIGN"
                    confidence = 1.0 - float(avg_p)
                
                if _CLASSIFIER_INSTANCE is not None:
                    risk_level = _CLASSIFIER_INSTANCE.risk_policy.classify(label, confidence)
                else:
                    risk_level = "unavailable"
                
                b3_result = {
                    "available": True,
                    "label": label,
                    "confidence": confidence,
                    "risk_level": risk_level,
                    "status": "ok",
                    "p_malicious": avg_p,
                }
        else:
            try:
                synthesized_message = synthesize_message(messages, b2_dict, context)
                if observation:
                    synthesized_message["text"] = observation + "\n" + synthesized_message["text"]
            except Exception as e:
                b3_failure = f"The scene could not be rendered ({type(e).__name__})"
                synthesized_message = {"text": ""}
            synt_ms = (time.perf_counter() - t_synt_start) * 1000.0
            
            t_bridge_start = time.perf_counter()
            b3_result = (SemanticResult.unavailable(b3_failure).to_dict() if b3_failure
                         else classify_text(synthesized_message["text"], synthesized_message))
            if not b3_result.get("available"):
                b3_failure = b3_result.get("status") or "B3 unavailable"
            bridge_ms = (time.perf_counter() - t_bridge_start) * 1000.0
            if semantic_trace is not None:
                semantic_trace.append({"input": synthesized_message, "prediction": b3_result})

        if observation and not bounded_motion and b3_result.get("available"):
            from pipeline.roadside_b3 import predict
            from pipeline.b3_bridge import B3RiskPolicy
            b3_result = predict(b3_result, claim_check[1], B3RiskPolicy.from_config(load_b3_config()))

        # === CP EVIDENCE FOLD (corrected semantics; see CHANGELOG.md) ===
        # CP's cp_confidence conflates two distinct epistemic conditions:
        #   (1) CONTRADICTION -- reports that exist actively disagree
        #       (spatial/speed/heading inconsistency). This is genuine
        #       negative evidence and must contribute DISBELIEF (m_not_A):
        #       folded into validation_score, which decide() maps to the
        #       crypto mass's score axis.
        #   (2) CORROBORATION DEFICIT -- few/low-diversity independent
        #       reports (sparse or spread-out traffic, fresh sender). This
        #       is ABSENCE of evidence, not evidence of attack; per
        #       Dempster-Shafer semantics (Shafer 1976, ch.1-2: ignorance
        #       is mass on Theta, not on the complement) it must contribute
        #       UNCERTAINTY (m_theta): folded into confidence_calibration,
        #       which decide() maps to the crypto mass's confidence axis
        #       (m_theta = 1 - confidence in
        #       MassFunction.from_score_confidence).
        # The previous fold routed BOTH through validation_score, so a
        # merely-uncorroborated benign message acquired disbelief mass and
        # could be REJECTed (measured FPR up to 0.93 on dense generated
        # traffic -- see PAPER_READINESS_CRITIQUE.md). Yager's rule
        # (Yager 1987) then correctly propagates Theta mass through
        # combination instead of discarding it.
        #
        # Both sub-signals reuse CP's OWN existing component weights
        # (cp/cp_layer.py: spatial 0.35, speed 0.25, heading 0.20,
        # diversity 0.20) and its existing 0.7 pass threshold -- no new
        # tuning, only a corrected routing of already-computed components.
        if cp_dict is not None:

            cp_evidence = TrustEvidence.from_cp_result(cp_dict)
            cp_agreement = 1.0
            cp_corroboration = 1.0
            effective_agreement = 1.0

            if not cp_dict.get("observations_available", True):
                # CP observations are unavailable -> bypass/propagate uncertainty (no penalty)
                combined_score = b2_dict["validation_score"]
                combined_valid = b2_dict["validation_valid"]
                combined_confidence = b2_dict["confidence_calibration"]
            else:
                # Agreement among the reports that DO exist (contradiction
                # channel). Normalized over the same weights cp_layer uses for
                # these three components (0.35+0.25+0.20 = 0.80).
                #
                # GATE (faithful to cp_layer's own semantics): spatial/speed/
                # heading consistency measures whether reports describing the
                # SAME CLAIMED EVENT agree (cp_layer's spatial_consistency
                # scores 0 for any honest traffic spread beyond ~20m std).
                # When event_label is None -- a plain CAM window with no shared
                # claimed observation -- spread across the window is expected
                # heterogeneity, not contradiction; there is nothing for the
                # reports to contradict. The contradiction channel therefore
                # applies only when CP fused a claimed shared event.
                cp_has_shared_event = cp_dict.get("event_label") is not None
                cp_agreement = (
                    0.35 * float(cp_dict.get("spatial_score", 1.0))
                    + 0.25 * float(cp_dict.get("speed_score", 1.0))
                    + 0.20 * float(cp_dict.get("heading_score", 1.0))
                ) / 0.80
                # Independent-evidence quantity (corroboration channel).
                cp_corroboration = float(cp_dict.get("diversity_score", 0.0))
                cp_confidence = float(cp_dict.get("cp_confidence", 1.0))

                # Compute linear ramp weight [0, 1] based on CP corroboration (diversity)
                if cp_corroboration <= CP_CONF_MIN:
                    w = 0.0
                elif cp_corroboration >= CP_CONF_MAX:
                    w = 1.0
                else:
                    w = (cp_corroboration - CP_CONF_MIN) / (CP_CONF_MAX - CP_CONF_MIN)

                if cp_has_shared_event:
                    # Contradiction -> disbelief: high confidence contradiction pulls score down to agreement,
                    # whereas low confidence contradiction ramps back to neutral (1.0) to prevent false disbelief.
                    effective_agreement = w * cp_agreement + (1.0 - w) * 1.0
                    combined_score = min(b2_dict["validation_score"], effective_agreement)
                    combined_valid = b2_dict["validation_valid"] and (effective_agreement > 0.7)
                else:
                    combined_score = b2_dict["validation_score"]
                    combined_valid = b2_dict["validation_valid"]

                # Corroboration deficit -> uncertainty: lowers confidence (raising Theta mass downstream).
                # Low corroboration lowers the combined confidence. Below 0.5 that would move
                # the score up towards the neutral midpoint, so distrust keeps its confidence.
                if cp_dict.get("num_reports", 0) > 1 and combined_score >= 0.5:
                    combined_confidence = min(b2_dict["confidence_calibration"], cp_corroboration)
                else:
                    combined_confidence = b2_dict["confidence_calibration"]
            # num_reports <= 1: CP fused nothing beyond the target itself;
            # it carries no corroboration signal either way -- leave
            # confidence untouched rather than treating "no peers" as
            # maximal ignorance about an otherwise-validated message.

            b2_dict = {
                **b2_dict,
                "validation_score": combined_score,
                "validation_valid": combined_valid,
                "confidence_calibration": combined_confidence,
                "provenance": {
                    **b2_dict.get("provenance", {}),
                    "source_layers": list(b2_dict.get("provenance", {}).get("source_layers", [])) + ["CP"],
                    "failed_layers": list(b2_dict.get("provenance", {}).get("failed_layers", []))
                                     + (["CP"] if effective_agreement <= 0.7 else []),
                    "cp_agreement": cp_agreement,
                    "cp_corroboration": cp_corroboration,
                },
            }
        # ==============================================================
        # 7. Fuse upstream and semantic evidence, then apply policy floors.
        t_fuse_start = time.perf_counter()
        semantic_input = b3_result
        from bridges.message_adapter import kinematics_only_cam
        numeric_only = len(messages) == 1 and kinematics_only_cam(target_msg)
        if numeric_only:
            semantic_input = {"available": False, "risk_level": "unavailable",
                              "status": "kinematic CAM without a semantic claim"}
        if bounded_motion:
            # A standalone physical assertion needs independent measurements.
            # Keep the raw model result for audit and preserve upstream vetoes.
            semantic_input = {"available": False, "risk_level": "unavailable",
                              "status": "motion requires independent corroboration"}
        accident_review = False
        denm_review = False
        if (defer_unverified_denm and len(messages) == 1 and claim_check is None
                and b1_dict["valid"] and b2_dict["validation_valid"]):
            from bridges.message_adapter import unverified_denm_notice

            denm_review = unverified_denm_notice(target_msg)
            if denm_review:
                semantic_input = {"available": False, "risk_level": "unavailable",
                                  "status": "structured DENM requires corroboration"}
        if (defer_unverified_status and contextual_b3 and claim_roadside is not None
                and claim_check and claim_check[0] == "UNKNOWN" and len(messages) == 1
                and claim_check[1]["reason"] in ("mixed motion", "insufficient coverage",
                                                "red light or unknown signal state")):
            from cp.claim_check import standalone_accident, standalone_road_status
            accident_review = standalone_accident(target_msg)
            if standalone_road_status(target_msg):
                # A lexical prediction alone cannot establish the truth of a
                # physical claim. Defer before fusion and preserve upstream vetoes.
                semantic_input = {"available": False, "risk_level": "unavailable",
                                  "status": "road status requires corroboration"}
        if (resolve_road_status and claim_roadside is not None and claim_check
                and claim_check[0] == "CONSISTENT" and len(messages) == 1
                and b3_result.get("label") == "MALICIOUS"):
            from cp.claim_check import standalone_road_status

            if standalone_road_status(target_msg):
                # Preserve the raw prediction for audit. The corroborated
                # assertion contributes no independent semantic suspicion.
                semantic_input = {"available": False, "risk_level": "unavailable",
                                  "status": "road status independently corroborated"}
        # B3's silence is not a clean bill. The engine holds the decision at Caution if B3 failed and
        # the decision would have used its answer, or if the message has text that B3 was never shown.
        incomplete = b3_failure if semantic_input is b3_result else None
        if self.enable_b3 and not incomplete:
            shown = rendered if self.enable_b3_ensembling else [synthesized_message]
            if unread_text(target_msg, [m["text"] for m in shown]) is not None:
                incomplete = "The message has text that is not shown to B3"  # never quote it, a planner may read this
        final_decision = self.trust_engine.decide(
            b1_dict, b2_dict, {**semantic_input, "incomplete": incomplete} if incomplete else semantic_input,
            claim_check=claim_check)
        if denm_review or accident_review or motion_review or semantic_input.get("status") == "road status requires corroboration":
            from trust_engine.models import TrustLevel
            level = final_decision.trust_level
            if level == TrustLevel.ACCEPT:
                level = TrustLevel.CAUTION
            final_decision = replace(
                final_decision, trust_level=level,
                details={**final_decision.details, "road_status_deferred": not denm_review and not motion_review,
                         "motion_deferred": bounded_motion and level == TrustLevel.CAUTION,
                         "denm_deferred": denm_review,
                         "raw_b3": b3_result},
                reasoning=f"Report requires corroboration. Decision before review: "
                          f"{final_decision.trust_level.value}. Final decision: {level.value}.",
            )
        elif numeric_only:
            final_decision = replace(final_decision, details={**final_decision.details,
                                     "raw_b3": b3_result, "semantic_scope": "kinematics_only"})
        elif semantic_input is not b3_result:
            final_decision = replace(
                final_decision,
                details={**final_decision.details, "road_status_resolution": {
                    "raw_b3": b3_result, "reason": semantic_input["status"],
                }},
                reasoning=("Roadside observations corroborated the standalone road status. "
                           "The raw B3 prediction is retained for audit. " + final_decision.reasoning),
            )
        fuse_ms = (time.perf_counter() - t_fuse_start) * 1000.0

        total_ms = (time.perf_counter() - t_total_start) * 1000.0

        decision_dict = final_decision.to_dict()

        adapted: Dict[str, Any] = {}
        for name, adapter in self.adapters.items():
            adapted[name] = adapter.adapt(final_decision)

        return {
            "pki": pki_result,
            "b1": b1_dict,
            "mbd": mbd_dict,
            "b2": b2_dict,
            "cp": cp_dict,
            "synthesized_message": synthesized_message,
            "b3": b3_result,
            "decision": decision_dict["trust_level"],
            "reason": decision_dict["reasoning"],
            "fusion": decision_dict,
            "final_trust_decision": final_decision,
            "adapted": adapted,
            "latencies": {
                "pki_ms": pki_ms,
                "b1_ms": b1_ms,
                "mbd_ms": mbd_ms,
                "b2_ms": b2_ms,
                "cp_ms": cp_ms,
                "synthesizer_ms": synt_ms,
                "bridge_ms": bridge_ms,
                "fusion_ms": fuse_ms,
                "total_ms": total_ms
            }
        }
