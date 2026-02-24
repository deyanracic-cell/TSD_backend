import enum


class BarcodeType(str, enum.Enum):
    """Перечислений типов штрихкодов возвращаемых из 1С при проверки в barcodeinfo.
    https://confluence.dv-nevada.ru/pages/viewpage.action?pageId=25854131
    """

    PALLET = "PALLET"  # – штрих-код паллета,
    SITE = "SITE"  # – штрих-код местоположения,
    WARES = "WARES"  # – штрих-код товара,
    ACTION = "ACTION"  # – штрих-код действия,
    PRICETAG = "PRICETAG"  # – штрих-код ценника,
    USER = "USER"  # – штрих-код пользователя 1С,
    MARK = "MARK"  # - алкогольная марка (штрих-код вшитый в PDF417),
    MARK_2018 = (
        "MARK_2018"  # - алкогольная марка нового формата (начиная с 01.07.2018),
    )
    MARK_FSM = (
        "MARK_FSM"  # - федеральная специальная марка (вшита в на акцизе бутылки);
    )
    MARK_EM = "MARK_EM"  # - акцизная марка (вшита в DataMatrix на акцизе бутылки);
    BOX = "BOX"  # - это штрих-код коробки (методы работы с коробками: Работа с коробками).
    CONTROLMARK = "CONTROLMARK"  #  - штрих-код марки честного знака.
    NONE = "NONE"  #  - неизвестный тип штрихкода.

    def __eq__(self, __value: object) -> bool:
        """Сравнение перечисления со строкой без учета регистра символов.

        Args:
            __value (object): значение с которым выполняется сравнение.

        Returns:
            bool: True, если значения равны.
        """
        if isinstance(__value, (str, BarcodeType)):
            return self.value.upper() == __value.upper()
        return super().__eq__(__value)
