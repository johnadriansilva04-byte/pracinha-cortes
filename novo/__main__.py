"""Comando: python -m novo [servidor-motor]"""
from .servidor import servir

if __name__ == "__main__":
    from cofre import reserva_se_preciso
    reserva_se_preciso()
    servir()
