import pytest

from common.setmark.setmark import ProductType, ProductTypeHMS
from common.setmark.exceptions import SetmarkException


class TestProductTypeMapping:
    def test_conserve_maps_to_canned_food(self):
        result = ProductType.from_product_type_hms(ProductTypeHMS.CONSERVE)
        assert result == ProductType.CANNED_FOOD
        assert result == 25

    def test_all_hms_types_have_mapping(self):
        type_map = ProductType._get_type_map()

        mapped_types = [
            ProductTypeHMS.OTP,
            ProductTypeHMS.BICYCLE,
            ProductTypeHMS.PERFUMERY,
            ProductTypeHMS.LP,
            ProductTypeHMS.MILK,
            ProductTypeHMS.SHOES,
            ProductTypeHMS.TOBACCO,
            ProductTypeHMS.WATER,
            ProductTypeHMS.ELECTRONICS,
            ProductTypeHMS.TIRES,
            ProductTypeHMS.SOFTDRINKS,
            ProductTypeHMS.BIO,
            ProductTypeHMS.ANTISEPTIC,
            ProductTypeHMS.CONSERVE,
            ProductTypeHMS.SEAFOOD,
            ProductTypeHMS.PETFOOD,
            ProductTypeHMS.VEGETABLEOIL,
        ]

        for hms_type in mapped_types:
            assert hms_type in type_map, f"{hms_type} should be in type map"
            result = ProductType.from_product_type_hms(hms_type)
            assert result != ProductType.DEFAULT, (
                f"{hms_type} should not map to DEFAULT"
            )

    def test_unmapped_type_raises_exception(self):
        type_map = ProductType._get_type_map()

        unmapped_types = [
            "NABEER",
        ]

        for hms_type in unmapped_types:
            assert hms_type not in type_map, f"{hms_type} should not be in type map"
            with pytest.raises(SetmarkException) as exc_info:
                ProductType.from_product_type_hms(hms_type)
            assert "Невозможно сопоставить формат маркировки HMS" in str(exc_info.value)

    def test_specific_mappings(self):
        mappings = {
            ProductTypeHMS.OTP: ProductType.TOBACCO,
            ProductTypeHMS.TOBACCO: ProductType.TOBACCO,
            ProductTypeHMS.SHOES: ProductType.SHOES,
            ProductTypeHMS.FOOTWEAR: ProductType.SHOES,
            ProductTypeHMS.PERFUMERY: ProductType.PERFUME,
            ProductTypeHMS.PERFUMES: ProductType.PERFUME,
            ProductTypeHMS.LP: ProductType.LIGHT_INDUSTRIES,
            ProductTypeHMS.LIGHT_INDUSTRY: ProductType.LIGHT_INDUSTRIES,
            ProductTypeHMS.TIRES: ProductType.TIRES,
            ProductTypeHMS.TYRES: ProductType.TIRES,
            ProductTypeHMS.ELECTRONICS: ProductType.PHOTO,
            ProductTypeHMS.PHOTO: ProductType.PHOTO,
            ProductTypeHMS.MILK: ProductType.MILK,
            ProductTypeHMS.WATER: ProductType.WATER,
            ProductTypeHMS.BICYCLE: ProductType.BICYCLE,
            ProductTypeHMS.BICYCLES: ProductType.BICYCLE,
            ProductTypeHMS.SOFTDRINKS: ProductType.WATER_AND_BEVERAGES,
            ProductTypeHMS.WATER_AND_BEVERAGES: ProductType.WATER_AND_BEVERAGES,
            ProductTypeHMS.BIO: ProductType.DIETARYSUP,
            ProductTypeHMS.DIETARYSUP: ProductType.DIETARYSUP,
            ProductTypeHMS.ANTISEPTIC: ProductType.ANTISEPTIC,
            ProductTypeHMS.DRAFT_BEER: ProductType.DRAFT_BEER,
            ProductTypeHMS.MEDICAL_DEVICES: ProductType.MEDICAL_DEVICES,
            ProductTypeHMS.SEAFOOD: ProductType.CAVIAR,
            ProductTypeHMS.CAVIAR: ProductType.CAVIAR,
            ProductTypeHMS.DRAFT_CAVIAR: ProductType.DRAFT_CAVIAR,
            ProductTypeHMS.PETFOOD: ProductType.PET_FOOD,
            ProductTypeHMS.PET_FOOD: ProductType.PET_FOOD,
            ProductTypeHMS.VEGETABLEOIL: ProductType.OIL,
            ProductTypeHMS.OIL: ProductType.OIL,
            ProductTypeHMS.CONSERVE: ProductType.CANNED_FOOD,
            ProductTypeHMS.CANNED_FOOD: ProductType.CANNED_FOOD,
            ProductTypeHMS.NONALCOHOLIC_BEER: ProductType.NONALCOHOLIC_BEER,
            ProductTypeHMS.VETERINARY_DRUGS: ProductType.VETERINARY_DRUGS,
            ProductTypeHMS.REHABILITATION_MEANS: ProductType.REHABILITATION_MEANS,
            ProductTypeHMS.DRAFT_BEVERAGES: ProductType.DRAFT_BEVERAGES,
            ProductTypeHMS.COSMETICS_AND_HOUSEHOLD_CHEMICALS: ProductType.COSMETICS_AND_HOUSEHOLD_CHEMICALS,
            ProductTypeHMS.GROCERIES: ProductType.GROCERIES,
            ProductTypeHMS.ENGINE_OIL: ProductType.ENGINE_OIL,
            ProductTypeHMS.BUILDING_MATERIALS: ProductType.BUILDING_MATERIALS,
            ProductTypeHMS.SWEETS: ProductType.SWEETS,
            ProductTypeHMS.SPORTS_NUTRITION: ProductType.SPORTS_NUTRITION,
            ProductTypeHMS.CHILDREN: ProductType.CHILDREN,
        }

        for hms_type, expected_setmark_type in mappings.items():
            result = ProductType.from_product_type_hms(hms_type)
            assert result == expected_setmark_type, (
                f"{hms_type} should map to {expected_setmark_type}, got {result}"
            )

    def test_conserve_value(self):
        assert ProductTypeHMS.CONSERVE.value == "CONSERVE"
        assert ProductType.CANNED_FOOD.value == 25
