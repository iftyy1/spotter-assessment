from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient


def _mock_routes(origin, dest):
    return [
        {
            "id": f"route-{i}",
            "name": f"Route {i}",
            "via_label": f"via I-{70 + i * 10}",
            "coordinates": [
                [origin[1], origin[0]],
                [(origin[1] + dest[1]) / 2 + (i - 2) * 0.2, (origin[0] + dest[0]) / 2 + (i - 2) * 0.15],
                [dest[1], dest[0]],
            ],
            "distance_miles": 100.0 + i * 10.0,
            "duration_seconds": 5400.0 + i * 600.0,
            "steps": [{"distance": (100.0 + i * 10.0) * 1609.344, "duration": 5400.0 + i * 600.0}],
        }
        for i in (1, 2, 3)
    ]


def _mock_hourly_series(points, start_dt, end_dt):
    base = start_dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    times = [base + timedelta(hours=h) for h in range(52)]
    out = []
    for idx, (lat, lon) in enumerate(points):
        # Give higher latitude points stronger wind so routes differ in risk
        wind_val = 46.0 if lat > 41.0 else 18.0
        out.append(
            {
                "times": times,
                "wind": [wind_val] * len(times),
                "gust": [wind_val + 8.0] * len(times),
                "rain": [0.05] * len(times),
                "snow": [0.0] * len(times),
                "temp": [42.0] * len(times),
                "code": [2] * len(times),
            }
        )
    return out


class RoutingAPITests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")

    def test_plan_route_validation_error(self):
        resp = self.client.post("/api/plan-route/", data={"origin": "Chicago"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("details", resp.data)

    @patch("routing.services.weather.fetch_hourly_series_for_points", side_effect=_mock_hourly_series)
    @patch("routing.services.trip_planner.fetch_hourly_series_for_points", side_effect=_mock_hourly_series)
    @patch("routing.services.trip_planner.fetch_three_routes", side_effect=_mock_routes)
    def test_plan_route_full_pipeline_with_heavy_load(self, *_mocks):
        dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        payload = {
            "origin": "Chicago, IL",
            "origin_lat": 41.8781,
            "origin_lon": -87.6298,
            "destination": "Indianapolis, IN",
            "destination_lat": 39.7684,
            "destination_lon": -86.1581,
            "departure_time": dep,
            "load_weight_lbs": 45_000,
            "sample_interval_miles": 25,
        }
        resp = self.client.post("/api/plan-route/", data=payload, format="json")
        self.assertEqual(resp.status_code, 200)
        data = resp.data

        self.assertEqual(len(data["routes"]), 3)
        self.assertIn("recommendation", data)
        self.assertIn("heatmap", data)
        self.assertEqual(len(data["heatmap"]["hours"]), 49)  # 0..48h inclusive
        self.assertGreater(len(data["heatmap"]["points"]), 0)

        # Verify rank 1 is recommended and checkpoints carry risk & weather
        self.assertTrue(data["routes"][0]["is_recommended"])
        first_cp = data["routes"][0]["checkpoints"][0]
        self.assertIn("weather", first_cp)
        self.assertIn("risk", first_cp)
        self.assertIn("eta_iso", first_cp)
