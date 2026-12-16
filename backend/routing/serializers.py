from datetime import datetime, timedelta, timezone
from rest_framework import serializers


class PlanRouteRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=255, required=True, allow_blank=False)
    destination = serializers.CharField(max_length=255, required=True, allow_blank=False)
    origin_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90.0, max_value=90.0)
    origin_lon = serializers.FloatField(required=False, allow_null=True, min_value=-180.0, max_value=180.0)
    destination_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90.0, max_value=90.0)
    destination_lon = serializers.FloatField(required=False, allow_null=True, min_value=-180.0, max_value=180.0)
    departure_time = serializers.DateTimeField(required=True)
    load_weight_lbs = serializers.FloatField(required=True, min_value=0.0, max_value=200_000.0)
    sample_interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure_time(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        else:
            value = value.astimezone(timezone.utc)

        now = datetime.now(timezone.utc)
        if value < now - timedelta(hours=24):
            raise serializers.ValidationError(
                "Departure time cannot be more than 24 hours in the past."
            )
        if value > now + timedelta(days=12):
            raise serializers.ValidationError(
                "Departure time must be within the next 12 days for hourly weather forecast coverage."
            )
        return value

    def validate(self, attrs):
        if (attrs.get("origin_lat") is None) != (attrs.get("origin_lon") is None):
            raise serializers.ValidationError("Both origin_lat and origin_lon must be provided together.")
        if (attrs.get("destination_lat") is None) != (attrs.get("destination_lon") is None):
            raise serializers.ValidationError(
                "Both destination_lat and destination_lon must be provided together."
            )
        return attrs
