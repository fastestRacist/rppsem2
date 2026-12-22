class DomainError(Exception):
    def __init__(self, status_code, error, detail):
        self.status_code = status_code
        self.error = error
        self.detail = detail
        super().__init__(detail)
