from finish.repository import ProductRepository
from workshop_db import transaction
from workshop_http import Problem


def get_product(repository: ProductRepository, product_id):
    with transaction(repository.path) as connection:
        product = repository.read_product(connection, product_id)
    if product is None:
        raise Problem(404, 'product_not_found', product_id=product_id)
    return product
