from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("unirse/", views.unirse, name="unirse"),
    path("crear/", views.crear_junta_view, name="crear_junta"), # <-- Aquí debe coincidir
    path("junta/<str:codigo>/", views.ver_junta, name="ver_junta"),
    
    # APIs
    path("api/crear_junta/", views.api_crear_junta, name="api_crear_junta"),
    path("api/buscar_junta/<str:codigo>/", views.api_buscar_junta, name="api_buscar_junta"),
    path("api/confirmar_pago_colateral/", views.confirmar_pago_colateral, name="confirmar_pago_colateral"),
    path("api/confirmar_pago_aporte/", views.confirmar_pago_aporte, name="confirmar_pago_aporte"),
    path("api/liquidar_ronda/<str:codigo>/", views.api_liquidar_ronda, name="api_liquidar_ronda"),
    path("api/mi_historial/", views.api_mi_historial, name="api_mi_historial"),
    path("api/cron/liquidar-ronda/", views.cron_liquidar_ronda, name="cron_liquidar_ronda"),
    path("api/stellar/preparar_tx/", views.api_stellar_preparar_tx, name="api_stellar_preparar_tx"),
    path("api/stellar/enviar_tx/", views.api_stellar_enviar_tx, name="api_stellar_enviar_tx"),
]
