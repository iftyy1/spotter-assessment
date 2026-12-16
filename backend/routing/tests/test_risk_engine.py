from django.test import SimpleTestCase

from routing.services.risk_engine import (
    RISK_HIGH,
    RISK_LOW,
    RISK_MODERATE,
    RISK_NO_TRAVEL,
    RISK_SEVERE,
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
)


class RiskEngineTests(SimpleTestCase):
    def test_wind_base_thresholds_light_load(self):
        cases = [
            (0.0, RISK_LOW),
            (24.9, RISK_LOW),
            (25.0, RISK_MODERATE),
            (34.9, RISK_MODERATE),
            (35.0, RISK_HIGH),
            (44.9, RISK_HIGH),
            (45.0, RISK_SEVERE),
            (54.9, RISK_SEVERE),
            (55.0, RISK_NO_TRAVEL),
            (72.0, RISK_NO_TRAVEL),
        ]
        for wind, expected in cases:
            level, base, escalated, _ = classify_wind(wind, load_weight_lbs=20_000)
            self.assertEqual(level, expected, f"wind={wind}")
            self.assertEqual(base, expected)
            self.assertFalse(escalated)

    def test_wind_load_escalation_rules(self):
        # >=55 mph -> No Travel for ANY load (even 0 lb empty trailer)
        level, _, escalated, _ = classify_wind(55.0, 0)
        self.assertEqual(level, RISK_NO_TRAVEL)
        self.assertFalse(escalated)

        # 45-54 mph + <= 30,000 lb -> Severe (not escalated)
        level, base, escalated, _ = classify_wind(48.0, 30_000)
        self.assertEqual(level, RISK_SEVERE)
        self.assertEqual(base, RISK_SEVERE)
        self.assertFalse(escalated)

        # 45-54 mph + > 30,000 lb -> No Travel (escalated!)
        level, base, escalated, reason = classify_wind(45.0, 30_001)
        self.assertEqual(level, RISK_NO_TRAVEL)
        self.assertEqual(base, RISK_SEVERE)
        self.assertTrue(escalated)
        self.assertIn("30,000", reason)

        # 35-44 mph + <= 40,000 lb -> High (not escalated)
        level, base, escalated, _ = classify_wind(40.0, 40_000)
        self.assertEqual(level, RISK_HIGH)
        self.assertEqual(base, RISK_HIGH)
        self.assertFalse(escalated)

        # 35-44 mph + > 40,000 lb -> Severe (escalated!)
        level, base, escalated, reason = classify_wind(35.0, 40_001)
        self.assertEqual(level, RISK_SEVERE)
        self.assertEqual(base, RISK_HIGH)
        self.assertTrue(escalated)
        self.assertIn("40,000", reason)

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.0), RISK_LOW)
        self.assertEqual(classify_rain(0.09), RISK_LOW)
        self.assertEqual(classify_rain(0.10), RISK_MODERATE)
        self.assertEqual(classify_rain(0.24), RISK_MODERATE)
        self.assertEqual(classify_rain(0.25), RISK_HIGH)
        self.assertEqual(classify_rain(0.49), RISK_HIGH)
        self.assertEqual(classify_rain(0.50), RISK_SEVERE)
        self.assertEqual(classify_rain(1.00), RISK_SEVERE)
        self.assertEqual(classify_rain(1.01), RISK_NO_TRAVEL)

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.0), RISK_LOW)
        self.assertEqual(classify_snow(0.49), RISK_LOW)
        self.assertEqual(classify_snow(0.5), RISK_MODERATE)
        self.assertEqual(classify_snow(0.99), RISK_MODERATE)
        self.assertEqual(classify_snow(1.0), RISK_HIGH)
        self.assertEqual(classify_snow(1.99), RISK_HIGH)
        self.assertEqual(classify_snow(2.0), RISK_SEVERE)
        self.assertEqual(classify_snow(3.0), RISK_SEVERE)
        self.assertEqual(classify_snow(3.01), RISK_NO_TRAVEL)

    def test_combined_checkpoint_risk_uses_highest_hazard(self):
        # Moderate wind + Severe snow -> Severe overall
        res = evaluate_checkpoint_risk(wind_mph=28.0, rain_in_hr=0.05, snow_in_hr=2.5, load_weight_lbs=25_000)
        self.assertEqual(res.overall_level, RISK_SEVERE)
        self.assertEqual(res.risk_score, 4)
        self.assertEqual(res.primary_factors, ["Snow"])

        # Heavy load wind escalation overrides moderate rain
        res2 = evaluate_checkpoint_risk(wind_mph=46.0, rain_in_hr=0.15, snow_in_hr=0.0, load_weight_lbs=45_000)
        self.assertEqual(res2.overall_level, RISK_NO_TRAVEL)
        self.assertTrue(res2.load_escalated)
        self.assertIn("Wind (Load Escalated)", res2.primary_factors)
