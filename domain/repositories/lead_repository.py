from __future__ import annotations

from typing import Protocol
from dataclasses import dataclass, field


@dataclass(frozen=True)
class LeadFilters:
    busca: str = ''
    segmento: str = ''
    status: str | None = None
    temperatura: str = ''
    cidade: str = ''
    estado: str = ''
    data_tipo: str = 'cadastro'
    data_inicio: str = ''
    data_fim: str = ''
    atividade: str = ''
    retorno: str = ''
    ordenar: str = 'recentes'
    page: int = 1
    por_pagina: int = 25


@dataclass(frozen=True)
class LeadSearchPage:
    rows: list[dict]
    total: int
    page: int
    pages: int
    por_pagina: int
    options: dict = field(default_factory=dict)


class LeadRepository(Protocol):
    def search(self, filters: LeadFilters) -> LeadSearchPage:
        """Search the complete lead portfolio with filters and pagination."""
        raise NotImplementedError

    def get_by_id(self, lead_id: int) -> tuple[dict, list[dict], list[str]] | None:
        """Retorna lead, contatos e segmentos pelo ID ou None se não existir."""
        raise NotImplementedError

    def list_by_status(self, status: str | None = None) -> list[dict]:
        """Lista leads por status. Se status=None, retorna todos exceto 'Sem interesse'."""
        raise NotImplementedError

    def create(self, data: dict) -> int:
        """Cria um novo lead e retorna o ID."""
        raise NotImplementedError

    def update_status(self, lead_id: int, novo_status: str) -> bool:
        """Atualiza o status de um lead. Retorna True se atualizado."""
        raise NotImplementedError

    def add_contato(
        self,
        lead_id: int,
        tipo_contato: str,
        resultado: str,
        observacao: str | None = None,
        data_retorno: str | None = None,
        hora_retorno: str | None = None,
    ) -> bool:
        """Adiciona um contato ao lead."""
        raise NotImplementedError

    def get_retornos_agendados(self, data: str, mostrar_todos: bool = False) -> list[dict]:
        """Retorna retornos agendados. Se mostrar_todos=True, retorna todos agendados."""
        raise NotImplementedError

    def get_retornos_atrasados(self, data_ref: str) -> list[dict]:
        """Retorna retornos agendados antes da data de referência."""
        raise NotImplementedError

    def update(self, lead_id: int, data: dict) -> bool:
        """Atualiza campos de um lead. Retorna True se atualizado."""
        raise NotImplementedError

    def devolver_para_prospeccao(self, lead_id: int) -> bool:
        """Devolve lead para prospecção: desarquiva prospecção original e atualiza status."""
        raise NotImplementedError

    def has_sales(self, lead_id: int) -> bool:
        raise NotImplementedError
