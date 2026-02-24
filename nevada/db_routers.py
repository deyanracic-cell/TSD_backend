class SoftChequesRouter:
    def __init__(self):
        pass

    def db_for_read(self, model, **hints):
        if model._meta.app_label == "soft_cheques":
            return "soft_cheques"
        return "default"

    def db_for_write(self, model, **hints):
        if model._meta.app_label == "soft_cheques":
            return "soft_cheques"
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        # if obj1._meta.app_label == 'coupons' and obj2._meta.app_label == 'coupons':
        #     return True
        # return False
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == "soft_cheques":
            return False
        return None
