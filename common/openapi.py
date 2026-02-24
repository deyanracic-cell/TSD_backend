from typing import Any, List


def preprocessing_filter_spec(endpoints: List[Any]) -> List[Any]:
    """
    Фильтрует список маршрутов для генерации документации.
    """
    allowed_paths = [
        "/api/e-shop/pickings",
        "/api/e-shop/get-available-orders",
        "/api/e-shop/orders",
        "/api/e-shop/order-returns",
        "/api/e-shop/order-write-offs",
    ]

    filtered = []
    for endpoint_row in endpoints:
        path, path_regex, method, callback = endpoint_row
        if any(path.startswith(allowed_path) for allowed_path in allowed_paths):
            filtered.append(endpoint_row)

    return filtered
