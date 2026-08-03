from fastapi.testclient import TestClient

from app.main import app


def test_create_and_list_order():
    with TestClient(app) as client:
        product_response = client.post(
            "/products",
            json={
                "name": "Test Mouse",
                "price": "49.99",
            },
        )

        assert product_response.status_code == 201

        product = product_response.json()

        order_response = client.post(
            "/orders",
            json={
                "product_id": product["id"],
                "quantity": 2,
            },
        )

        assert order_response.status_code == 201

        created_order = order_response.json()

        assert created_order["product_id"] == product["id"]
        assert created_order["quantity"] == 2
        assert created_order["status"] == "created"

        list_response = client.get("/orders")

        assert list_response.status_code == 200

        orders = list_response.json()
        order_ids = [order["id"] for order in orders]

        assert created_order["id"] in order_ids


def test_create_order_for_missing_product():
    with TestClient(app) as client:
        response = client.post(
            "/orders",
            json={
                "product_id": 999999999,
                "quantity": 1,
            },
        )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Product not found",
    }