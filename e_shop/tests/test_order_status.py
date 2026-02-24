from e_shop.models import OrderStatus


def test_order_status_comparison():
    assert OrderStatus.NEW < OrderStatus.PAID
    assert OrderStatus.PAID > OrderStatus.NEW
    assert OrderStatus.NEW == OrderStatus.NEW
    assert OrderStatus.NEW != OrderStatus.PAID
    assert OrderStatus.NEW <= OrderStatus.NEW
    assert OrderStatus.NEW <= OrderStatus.PAID
    assert OrderStatus.PAID >= OrderStatus.NEW
    assert OrderStatus.PAID >= OrderStatus.PAID


def test_order_status_weight():
    assert OrderStatus.NEW.get_status_weight() == 10
    assert OrderStatus.PAID.get_status_weight() == 20
    assert OrderStatus.DONE.get_status_weight() == 90


def test_order_status_weights_dict():
    weights = OrderStatus.get_status_weights()
    assert weights[OrderStatus.NEW] == 10
    assert weights[OrderStatus.PAID] == 20
    assert weights[OrderStatus.DONE] == 90
