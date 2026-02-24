import enum


class KomtetTaskStatus(str, enum.Enum):
    # new - новая задача
    NEW = "new"

    # processing - обработка
    PROCESSING = "processing"

    # done - успешное выполнение
    DONE = "done"

    # error - ошибка фискализации
    ERROR = "error"
