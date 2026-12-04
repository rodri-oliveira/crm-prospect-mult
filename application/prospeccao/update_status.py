from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from domain.repositories.prospeccao_repository import ProspeccaoRepository
from infrastructure.repositories.sqlite_prospeccao_repository import SqliteProspeccaoRepository


@dataclass(frozen=True)
class UpdateProspecctionStatusRequest:
    prospeccao_id: int
    novo_status: str
    observacao: str | None
    data_retorno: str | None
    hora_retorno: str | None


@dataclass(frozen=True)
class UpdateProspecctionStatusResult:
    ok: bool
    redirect_to: str
    redirect_kwargs: dict[str, Any]
    message: str | None = None


def update_prospecction_status(req: UpdateProspecctionStatusRequest) -> UpdateProspecctionStatusResult:
    return update_prospecction_status_with_repo(req, SqliteProspeccaoRepository())


def update_prospecction_status_with_repo(
    req: UpdateProspecctionStatusRequest,
    repo: ProspeccaoRepository,
) -> UpdateProspecctionStatusResult:
    from application.shared.workflow import canonical_prospect_status, validate_schedule
    try:
        novo_status = canonical_prospect_status(req.novo_status)
        validate_schedule(req.data_retorno, req.hora_retorno, novo_status == 'Pediu para retornar')
    except ValueError as error:
        return UpdateProspecctionStatusResult(False, 'prospeccao_view', {'erro': str(error)})
    observacao = req.observacao
    data_retorno = req.data_retorno
    hora_retorno = req.hora_retorno
    from application.shared.workflow import TERMINAL
    if novo_status in TERMINAL:
        data_retorno = hora_retorno = None

    # 1. Validações prévias
    if novo_status == "Pediu para retornar" and not data_retorno:
        return UpdateProspecctionStatusResult(
            ok=False,
            redirect_to="prospeccao_view",
            redirect_kwargs={"erro": "Informe a data de retorno."},
        )
    if novo_status == "Pediu para retornar" and data_retorno and not hora_retorno:
        return UpdateProspecctionStatusResult(
            ok=False,
            redirect_to="prospeccao_view",
            redirect_kwargs={"erro": "Informe o horário de retorno."},
        )

    # 2. Atualização de status via repository (apenas após passar pelas validações)
    if novo_status == "Pediu para retornar":
        assert data_retorno is not None
        repo.agendar_retorno(
            req.prospeccao_id,
            data_retorno=data_retorno,
            hora_retorno=hora_retorno,
            observacao=observacao,
        )
        return UpdateProspecctionStatusResult(
            ok=True,
            redirect_to="agendamentos_view",
            redirect_kwargs={},
        )
    else:
        repo.update_status(
            req.prospeccao_id,
            novo_status,
            observacao=observacao,
            data_retorno=data_retorno,
            hora_retorno=hora_retorno,
            clear_retorno=not bool(data_retorno),  # limpa data_retorno antiga se não há nova data
        )

    if novo_status == "Descartado":
        repo.arquivar(req.prospeccao_id)

    return UpdateProspecctionStatusResult(
        ok=True,
        redirect_to="prospeccao_view",
        redirect_kwargs={},
    )
