class ReasonChoices:
    EXPIRATION_DATE = "expiration_date"
    SUBSTANDARD = "substandard"

    ITEMS = [
        EXPIRATION_DATE,
        SUBSTANDARD,
    ]

    CHOICES = (
        (EXPIRATION_DATE, "Списание брака по срокам годности"),
        (SUBSTANDARD, "Списание брака, потеря товарного вида"),
    )


class WriteOffTypeChoices:
    DEFECTIVE_AS_LOSSES = "defective_as_losses"

    ITEMS = [
        DEFECTIVE_AS_LOSSES,
    ]

    CHOICES = ((DEFECTIVE_AS_LOSSES, "Списание по браку на убытки"),)


class WriteOffSourceChoices:
    E_SHOP = "e_shop"

    ITEMS = [
        E_SHOP,
    ]

    CHOICES = ((E_SHOP, "Интернет магазин"),)
