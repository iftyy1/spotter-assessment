from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import PlanRouteRequestSerializer
from .services.geocoding import search_locations
from .services.routing_api import RoutingError
from .services.trip_planner import plan_weather_aware_trip
from .services.weather import WeatherServiceError


class HealthCheckView(APIView):
    def get(self, request):
        return Response({"status": "ok", "service": "spotter-weather-truck-routing"})


class GeocodeView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if len(query) < 2:
            return Response({"results": []})
        try:
            limit = max(1, min(10, int(request.query_params.get("limit", "6"))))
        except ValueError:
            limit = 6
        results = search_locations(query, limit=limit)
        return Response({"results": results})


class PlanRouteView(APIView):
    def post(self, request):
        serializer = PlanRouteRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid trip parameters", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        origin_coords = (
            (data["origin_lat"], data["origin_lon"])
            if data.get("origin_lat") is not None
            else None
        )
        dest_coords = (
            (data["destination_lat"], data["destination_lon"])
            if data.get("destination_lat") is not None
            else None
        )

        try:
            result = plan_weather_aware_trip(
                origin_query=data["origin"],
                destination_query=data["destination"],
                departure_dt=data["departure_time"],
                load_weight_lbs=data["load_weight_lbs"],
                sample_interval_miles=int(data["sample_interval_miles"]),
                origin_coords=origin_coords,
                destination_coords=dest_coords,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except WeatherServiceError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except Exception as exc:
            return Response(
                {"error": f"Unexpected error while planning trip: {exc}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(result, status=status.HTTP_200_OK)
