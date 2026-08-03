from fastapi.testclient import TestClient

from app.main import app


def test_create_and_list_product():
    with TestClient(app) as client:
        create_response = client.post(
            "/products",
            json={
                "name": "Test Keyboard",
                "price": "149.99",
            },
        )

        assert create_response.status_code == 201

        created_product = create_response.json()

        assert created_product["name"] == "Test Keyboard"
        assert created_product["price"] == "149.99"
        assert created_product["id"] > 0

        list_response = client.get("/products")

        assert list_response.status_code == 200

        products = list_response.json()
        product_ids = [product["id"] for product in products]

        assert created_product["id"] in product_ids