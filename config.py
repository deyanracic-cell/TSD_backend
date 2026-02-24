"""
Helperi dlya udobnogo chtenia configuracionnogo faila proyecta
"""

import configparser


class ProjectConfig:
    """
    Obertka nad personalom parametrov configuracii
    """

    def __init__(self, filenames=[], defaults={}):
        self.parser = configparser.ConfigParser()
        if filenames:
            self.parser.read(filenames)
        self.defauls = defaults

    def read(self, filenames):
        """
        Zagruzhaet congiguraciu is faila filenames
        """
        self.parser = configparser.ConfigParser()
        self.parser.read(filenames)

    def set_defaults(self, defaults):
        """
        Ustanavlivaet parametri proekta po umolchaniu
        """
        self.defauls = defaults

    def items(self, section):
        """
        Vozvrashaet spisok kortezhei (vale, key) is ukazannoi secii.
        V sluchae, esli takoi secii net, to vozvrashaetsya pustoi spisok
        """
        return self.parser.items(section) if self.parser.has_section(section) else []

    def get(self, section, option):
        """
        Bezopasno vozvrashaet znachenie configuracionnogo parametra option is razdela section
        """
        try:
            value = self.parser.get(section, option).strip()
            if not value:
                return self.defauls[(section, option)]
            return value
        except Exception:
            # if self.defauls.has_key((section,option)):
            if (section, option) in self.defauls:
                return self.defauls[(section, option)]
        return ""

    def get_bool(self, section, option):
        """
        Besopasno vozvrashaet bulevo is configa
        """
        value = self.get(section, option)
        if (isinstance(value, str)) and (value.upper() in ["TRUE", "TRUE"]):
            return True
        return False

    def get_int(self, section, option):
        """
        Besopasno vozvrashaet celoe chislo is configa
        """
        value = self.get(section, option)
        if isinstance(value, str):
            try:
                value = int(value)
            except Exception:
                value = 0
        return value

    def get_uint(self, section, option):
        """
        Besopasno Vozvrashaet poloshitelnoe celoe chislo is configa
        """
        value = self.get_int(section, option)
        if value < 0:
            value = 0
        return value

    def get_tuple(self, section, option):
        """
        Vosvrashsaet cortezh is opcii @option configa secii @section
        Razdelitel v confige - zapyataya
        Dopyskaetsya razdelenie po strokam
        :param str section: seciya nastroek
        :param str option: opciya secii
        :rtype: tuple
        """
        sep = ","
        return tuple([i.strip() for i in self.get(section, option).split(sep) if i])
