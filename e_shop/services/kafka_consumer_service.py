import json
import logging
from typing import Optional

from common.helpers import kafka_record_to_str
from common.kafka import LoaderService
from e_shop.models import OrderSoftChequeReturn, OrderSoftChequeReturnStatus
from e_shop.order_returns.dto import OrderReturnSoftChequeProcessing
from e_shop.order_returns.models import OrderReturnStatus
from e_shop.order_returns.serializers import OrderReturnSoftChequeProcessingSerializer
from e_shop.order_returns.services.order_return_service import OrderReturnService

logger = logging.getLogger(__name__)
# Сокрытие избыточных сообщений по взаимодействию с kafka.
logging.getLogger("kafka").setLevel(logging.INFO)


class SoftChequeStatusConsumerService(LoaderService[OrderSoftChequeReturn]):
    def _handle_record(self, record) -> Optional[OrderSoftChequeReturn]:
        try:
            logger.debug(f"Обработка сообщения: {kafka_record_to_str(record)}")
            data = json.loads(record.value)
            if not data:
                return None

            deserializer = OrderReturnSoftChequeProcessingSerializer(data=data)
            deserializer.is_valid(raise_exception=True)
            cheque_processing: OrderReturnSoftChequeProcessing = (
                deserializer.validated_data
            )

            logger.info(
                f"Получены данные о статусе чека возврата: {kafka_record_to_str(record)}"
            )

            return self._update_cheque_status(cheque_processing)
        except Exception as e:
            logger.error(
                f"Ошибка загрузки статуса чека возврата: {kafka_record_to_str(record)}. {e}"
            )
            raise

    @staticmethod
    def _update_cheque_status(
        cheque_processing: OrderReturnSoftChequeProcessing,
    ) -> OrderSoftChequeReturn:
        order_soft_cheque_return = OrderSoftChequeReturn.objects.get_by_order_id(
            cheque_processing.order_id
        )
        order_return = order_soft_cheque_return.order_return

        if cheque_processing.is_error:
            order_soft_cheque_return.status = OrderSoftChequeReturnStatus.ERROR
            order_soft_cheque_return.comment = cheque_processing.description

            OrderReturnService.change_status(order_return, OrderReturnStatus.ERROR)
        else:
            order_soft_cheque_return.status = OrderSoftChequeReturnStatus.SUCCESS
            OrderReturnService.change_status(order_return, OrderReturnStatus.DONE)

        order_soft_cheque_return.save()

        return order_soft_cheque_return
