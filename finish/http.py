from finish.issue import finish_sheet
from finish.lookup import get_product
from finish.repository import ProductRepository
from workshop_http import Problem, WorkshopHandler, identifier, positive_id, read_peer, run_server, service_arguments


class FinishService:
    def __init__(self, database, press_url=None):
        self.press_url = press_url
        self.products = ProductRepository(database)
        self.products.initialize()

    def finish(self, sheet_id):
        snapshot = read_peer(self.press_url, f'/sheets/{sheet_id}')
        return finish_sheet(self.products, sheet_id, snapshot)


class FinishHandler(WorkshopHandler):
    def route(self, method, parts, query, data):
        service = self.server.application
        match method, parts:
            case 'POST', ['products']:
                sheet = identifier(data.get('sheet_id'), 'sheet_id')
                product, created = service.finish(sheet)
                return (201 if created else 200), product.document()
            case 'GET', ['products', raw_id]:
                product_id = positive_id(raw_id, 'product_id')
                return 200, get_product(service.products, product_id).document()
            case _:
                raise Problem(404, 'route_not_found')


def main(argv=None):
    args = service_arguments('Woodblock finish service', 'press', argv)
    run_server(FinishHandler, FinishService(args.db, args.upstream), args.port)


if __name__ == '__main__':
    main()
