from datetime import datetime, timezone
from django.test import SimpleTestCase

from routing.services.recommender import rank_and_recommend_routes, summarize_route_risk
from routing.services.risk_engine import evaluate_checkpoint_risk
from routing.services.sampler import sample_route_checkpoints


def _make_route(
    route_id: str,
    no_travel_mi: float = 0.0,
    severe_mi: float = 0.0,
    high_mi: float = 0.0,
    avg_risk: float = 1.0,
    duration_sec: int = 10_000,
):
    return {
        "id": route_id,
        "name": f"Route {route_id}",
        "summary": {
            "total_distance_miles": 200.0,
            "total_duration_seconds": duration_sec,
            "average_risk": avg_risk,
            "has_no_travel": no_travel_mi > 0,
            "no_travel_miles": no_travel_mi,
            "severe_miles": severe_mi,
            "high_miles": high_mi,
            "moderate_miles": 0.0,
            "low_miles": max(0.0, 200.0 - no_travel_mi - severe_mi - high_mi),
        },
    }


class SamplerAndRecommenderTests(SimpleTestCase):
    def test_checkpoint_sampling_intervals_and_segment_sum(self):
        # Straight line roughly ~138 miles (2 degrees latitude)
        coords = [[-87.6298, 40.0], [-87.6298, 41.0], [-87.6298, 42.0]]
        dep = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

        for interval in (10, 25, 50):
            cps = sample_route_checkpoints(
                coordinates=coords,
                total_distance_miles=138.0,
                total_duration_seconds=7200.0,
                departure_dt=dep,
                interval_miles=interval,
            )
            self.assertGreaterEqual(len(cps), 3)
            self.assertEqual(cps[0]["distance_miles"], 0.0)
            self.assertEqual(cps[-1]["distance_miles"], 138.0)
            self.assertEqual(cps[0]["eta_offset_seconds"], 0)
            self.assertEqual(cps[-1]["eta_offset_seconds"], 7200)

            # Monotonic ETAs and exact total mile conservation
            for i in range(1, len(cps)):
                self.assertGreaterEqual(cps[i]["eta_offset_seconds"], cps[i - 1]["eta_offset_seconds"])
            seg_sum = sum(cp["segment_miles"] for cp in cps)
            self.assertAlmostEqual(seg_sum, 138.0, delta=0.25)

    def test_recommendation_priority_order(self):
        # 1. No Travel beats everything else (must avoid No Travel first)
        r_notravel = _make_route("A", no_travel_mi=10.0, severe_mi=0.0, high_mi=0.0, avg_risk=1.2, duration_sec=5000)
        r_severe = _make_route("B", no_travel_mi=0.0, severe_mi=25.0, high_mi=0.0, avg_risk=2.0, duration_sec=9000)
        ranked, rec = rank_and_recommend_routes([r_notravel, r_severe])
        self.assertEqual(rec["recommended_route_id"], "B")

        # 2. Fewest Severe miles wins over High miles & duration
        r1 = _make_route("1", severe_mi=20.0, high_mi=0.0, avg_risk=1.5, duration_sec=6000)
        r2 = _make_route("2", severe_mi=0.0, high_mi=50.0, avg_risk=2.1, duration_sec=8000)
        ranked, rec = rank_and_recommend_routes([r1, r2])
        self.assertEqual(rec["recommended_route_id"], "2")

        # 3. Tie on Severe -> Fewest High miles wins
        r1 = _make_route("1", severe_mi=10.0, high_mi=30.0, avg_risk=1.5, duration_sec=6000)
        r2 = _make_route("2", severe_mi=10.0, high_mi=10.0, avg_risk=1.9, duration_sec=9000)
        ranked, rec = rank_and_recommend_routes([r1, r2])
        self.assertEqual(rec["recommended_route_id"], "2")

        # 4. Tie on Severe & High -> Lowest average risk wins
        r1 = _make_route("1", severe_mi=0.0, high_mi=0.0, avg_risk=1.45, duration_sec=6000)
        r2 = _make_route("2", severe_mi=0.0, high_mi=0.0, avg_risk=1.20, duration_sec=7500)
        ranked, rec = rank_and_recommend_routes([r1, r2])
        self.assertEqual(rec["recommended_route_id"], "2")

        # 5. Tie on Severe, High, & Avg Risk -> Shortest travel time wins
        r1 = _make_route("1", severe_mi=0.0, high_mi=0.0, avg_risk=1.10, duration_sec=8400)
        r2 = _make_route("2", severe_mi=0.0, high_mi=0.0, avg_risk=1.10, duration_sec=7200)
        ranked, rec = rank_and_recommend_routes([r1, r2])
        self.assertEqual(rec["recommended_route_id"], "2")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertFalse(ranked[1]["is_recommended"])

    def test_summarize_route_risk_mileage_aggregation(self):
        cps = [
            {
                "segment_miles": 50.0,
                "weather": {"wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                "risk": evaluate_checkpoint_risk(10.0, 0.0, 0.0, 35_000).to_dict(),
            },
            {
                "segment_miles": 50.0,
                "weather": {"wind_mph": 40.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                "risk": evaluate_checkpoint_risk(40.0, 0.0, 0.0, 35_000).to_dict(),
            },
        ]
        summary = summarize_route_risk(cps, total_distance_miles=100.0, total_duration_seconds=5400)
        self.assertEqual(summary["low_miles"], 50.0)
        self.assertEqual(summary["high_miles"], 50.0)
        self.assertEqual(summary["average_risk"], 2.0)
        self.assertEqual(summary["peak_wind_mph"], 40.0)
