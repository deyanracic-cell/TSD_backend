from rest_framework.fields import SerializerMethodField
from rest_framework_mongoengine.serializers import DocumentSerializer
from .models import Employee, Employees, Zone, Schedule, RunTime
from rest_framework import serializers


class ZoneSerializer(DocumentSerializer):
    class Meta:
        model = Zone
        fields = ("name", "code")


class RunTimeSerializer(DocumentSerializer):
    zone = ZoneSerializer(many=False, read_only=True)
    event = SerializerMethodField("_get_event")
    location = SerializerMethodField("_get_location")

    class Meta:
        model = RunTime
        fields = ("event", "time_entry", "controller_id", "zone", "location")

    def _get_event(self, obj):
        return obj.get_event_display()

    def _get_location(self, obj):
        return obj.zone.controllers[obj.controller_id]["location"]


class ScheduleSerializer(DocumentSerializer):
    zones = ZoneSerializer(many=True, read_only=True)

    class Meta:
        model = Schedule
        fields = (
            "time_start",
            "time_end",
            "presence_view",
            "time_edit",
            "night",
            "presence",
            "zones",
        )


class ScheduleSerializerDebug(DocumentSerializer):
    zones = ZoneSerializer(many=True, read_only=True)
    run_times = RunTimeSerializer(many=True, read_only=True)

    class Meta:
        model = Schedule
        fields = (
            "time_start",
            "time_end",
            "zones",
            "run_times",
        )


class EmployeeSerializer(DocumentSerializer):
    hours = SerializerMethodField("_get_hours")
    schedule = SerializerMethodField("_get_schedule")
    proxy_code = SerializerMethodField("_get_proxy")
    direction_name = SerializerMethodField("_get_direction")
    time_edit = SerializerMethodField("_get_time_edit")  # FIXME удалить

    class Meta:
        model = Employee

        fields = (
            "code",
            "name",
            "full_name",
            "proxy_code",
            "direction_name",
            "post",
            "time_edit",
            "extra_work",
            "hours",
            "schedule",
            "female",
            "verif_day",
            "verif_night",
            "lunch_time",
        )

    def _get_direction(self, obj):
        if obj.direction:
            return obj.direction.name
        return None

    def _get_schedule(self, obj):
        return ScheduleSerializer(obj.current_schedule).data

    def _get_time_edit(self, obj):
        if obj.current_schedule:
            return obj.current_schedule.time_edit
        return None

    def _get_proxy(self, obj):
        try:
            return hex(int(float(obj.proxy)))[2:].upper()
        except TypeError:
            return None
        except ValueError:
            return None

    def _get_hours(self, obj):
        if obj.current_schedule:
            return dict(
                events=obj.current_schedule.events,
                hours_worked=obj.current_schedule.hours,
            )
        else:
            return dict(events=[], hours_worked=0)


class EmployeeHoursSerializer(DocumentSerializer):
    guid = SerializerMethodField("_get_guid")
    period = SerializerMethodField("_get_period")
    presenceSKUD = SerializerMethodField("_get_presenceSKUD")
    dayHours = SerializerMethodField("_get_day_hours")
    nightHours = SerializerMethodField("_get_night_hours")
    directionCode = SerializerMethodField("_get_directionCode")

    class Meta:
        model = Employee

        fields = (
            "guid",
            "period",
            "presenceSKUD",
            "dayHours",
            "nightHours",
            "directionCode",
        )

    def _get_guid(self, obj):
        return obj.code

    def _get_period(self, obj):
        return obj.period[0].strftime("%Y%m%d")

    def _get_presenceSKUD(self, obj):
        return obj.current_schedule.hours

    def _get_night_hours(self, obj):
        return obj.current_schedule.calculate_night

    def _get_day_hours(self, obj):
        return obj.current_schedule.calculate_day

    def _get_directionCode(self, obj):
        return obj.direction.code


class EmployeesHoursSerializer(DocumentSerializer):
    data = SerializerMethodField("_get_data")

    class Meta:
        model = Employees
        fields = ("data",)

    def _get_data(self, obj):
        return [EmployeeHoursSerializer(x).data for x in obj]


class EmployeesNameSerializer(serializers.Serializer):
    """
    Класс сериализации для поиска сотрудников по имени
    """

    third_name = serializers.CharField(max_length=25)
    second_name = serializers.CharField(max_length=25)
    first_name = serializers.CharField(max_length=25)

    @staticmethod
    def parse_query_params(data):
        """
        Метод для преобразования параметров запроса в пригодный для селеризавтора вид
        """
        return {
            "third_name": data.get("ThirdName"),
            "second_name": data.get("SecondName"),
            "first_name": data.get("FirstName"),
        }
