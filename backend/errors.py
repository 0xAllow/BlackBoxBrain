class ServiceError(Exception):
    def __init__(self, message, status=503, category=None, provider_status=None):
        self.message, self.status = message, status
        self.category,self.provider_status=category,provider_status
        super().__init__(message)

    def public(self):
        return {'error':self.message,**({'error_category':self.category} if self.category else {}),**({'provider_status':self.provider_status} if self.provider_status else {}),**({'diagnostics':self.diagnostics} if getattr(self,'diagnostics',None) else {})}
