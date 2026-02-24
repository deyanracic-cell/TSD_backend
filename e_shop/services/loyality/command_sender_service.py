from kafka import KafkaProducer

from e_shop.services.kafka_publisher_service import KafkaPublisherService
from e_shop.services.loyality.dto import (
    BaseOrderCommand,
    DeliveringOrderStartCommand,
    PickingOrderStartCommand,
)
from e_shop.services.loyality.serializers import (
    BaseOrderCommandSerializer,
    DeliveringOrderStartCommandSerializer,
    PickingOrderStartCommandSerializer,
)


class LoyalityCommandSenderService:
    """Отправка команд сервису лояльности."""

    _topic: str
    _producer: KafkaProducer
    _publisher: KafkaPublisherService

    def __init__(self, topic: str, producer: KafkaProducer) -> None:
        self._topic = topic
        self._producer = producer
        self._publisher = KafkaPublisherService(self._producer)

    def send_command(self, command: BaseOrderCommand) -> None:
        serializer_mapping = {
            PickingOrderStartCommand: PickingOrderStartCommandSerializer,
            DeliveringOrderStartCommand: DeliveringOrderStartCommandSerializer,
        }

        serializer = serializer_mapping.get(type(command), BaseOrderCommandSerializer)
        command_data = serializer(instance=command).data

        self._publisher.send(self._topic, command.key, command_data)

    def close(self) -> None:
        self._publisher.close()
