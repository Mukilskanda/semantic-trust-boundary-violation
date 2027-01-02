"""Errors found while reading the layers on 2 January 2027."""
import pytest

from cp import cp_layer
from pki.pki_layer import CertificateAuthority, pki_layer, sign_message


def reports(*headings):
    return [{"sender": i, "x": 0.0, "y": 0.0, "speed": 50.0, "heading": h} for i, h in enumerate(headings)]


def test_cars_driving_north_agree_on_their_heading():
    assert cp_layer(reports(359, 1, 0), "accident")["heading_score"] > 0.9
    assert cp_layer(reports(359, 1, 0), "accident", {0: 0.5, 1: 1.0})["heading_score"] > 0.9


@pytest.mark.parametrize("headings", [(80, 90, 100), (10, 30, 50), (0, 180), (90, 270, 90), (5, 95)])
def test_other_headings_score_as_before(headings):
    import numpy as np
    assert cp_layer(reports(*headings), "accident")["heading_score"] == round(max(0, 1 - np.std(headings) / 30), 3)


MESSAGE = {"header": {"station_id": 7}}


def verdict(ca, key, public, cert):
    return pki_layer(MESSAGE, sign_message(MESSAGE, key), cert, public, ca)["pki_pass"]


def test_only_certificates_of_the_authority_count():
    ca, other = CertificateAuthority(), CertificateAuthority()
    key, public, cert = ca.issue_certificate("car")
    own_key, own_public, own_cert = other.issue_certificate("car")
    assert verdict(ca, key, public, dict(cert))
    assert not verdict(ca, own_key, own_public, own_cert)  # made by the sender
    assert not verdict(ca, own_key, own_public, cert)      # a real certificate with another key
    ca.issue_certificate("car")                            # a second certificate does not end the first
    assert verdict(ca, key, public, cert)


def test_sender_cannot_hide_a_revocation_or_an_expiry():
    ca = CertificateAuthority()
    key, public, cert = ca.issue_certificate("car")
    copied = dict(cert)
    ca.revoke("car")
    assert not verdict(ca, key, public, copied)
    assert pki_layer(MESSAGE, b"", copied, public, ca)["revoked"]
    key, public, cert = ca.issue_certificate("old", validity_days=-1)
    assert not verdict(ca, key, public, {**cert, "expires_at": "2999-01-01T00:00:00"})


@pytest.mark.parametrize("attacks_first", [True, False])
def test_equal_scores_give_no_ranking(attacks_first, tmp_path):
    # A system that gives everybody the same score cannot tell attacks apart, in whatever order the rows come.
    pytest.importorskip("matplotlib")
    from evaluation.metrics_and_outputs import plot_roc_pr
    from semantic_evaluation.semantic_attack_metrics import pr_curve, roc_curve
    rows = [{"trust_score": 0.5, "truth_attacker": i < 10, "decision": "ACCEPT"} for i in range(20)]
    rows = rows if attacks_first else rows[::-1]
    assert roc_curve(rows)["auroc"] == pytest.approx(0.5)
    assert pr_curve(rows)["precision"][1:] == [0.5]
    assert plot_roc_pr(rows, "test", tmp_path)["auc_roc"] == pytest.approx(0.5)
