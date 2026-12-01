"""Clientes de LLM usados pelo ``LLMBidder``.

- ``AgnoLLMClient``: chamada real via Agno (OpenAI, Anthropic ou Ollama), com saída
  estruturada (Pydantic). Requer ``uv sync --extra llm`` e a chave do provedor.
- ``MockLLMClient``: heurística determinística (semente) que **imita** as respostas de um
  LLM a partir do contexto estruturado. Serve para rodar o protótipo e os testes sem
  chave de API. Não é um LLM: resultados com o mock não valem como resultado experimental.
- ``ScriptedLLMClient``: respostas roteirizadas, para testes unitários.
- ``CachingLLMClient``: cache por ``prompt_hash`` (mitigação de custo prevista na proposta).

Configuração por variável de ambiente ``BIDSIM_LLM`` (ver ``make_llm_client``):
``mock``, ``anthropic`` (ou ``anthropic:<modelo>``), ``openai:gpt-4o-mini``, ``ollama:llama3.2``.
Sem configuração, usa Anthropic se ``ANTHROPIC_API_KEY`` existir; senão, o mock.
"""

import hashlib
import json
import os
import random
import re
import time
from pathlib import Path
from typing import Any, Callable, Literal, Protocol, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class LLMDecision(BaseModel):
    """Saída estruturada exigida do LLM a cada decisão."""

    action: Literal["propor", "cobrir", "aguardar", "desistir", "abster", "lance_final"]
    price: float | None = Field(default=None, allow_inf_nan=False, description="Valor do lance, se action for propor, cobrir ou lance_final")
    justification: str = Field(default="", description="Explicação curta da decisão")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    forum_text: str | None = Field(default=None, max_length=280,
                                       description="Opcional: mensagem curta ao canal público entre licitantes")


class LLMNegotiation(BaseModel):
    """Resposta estruturada a um pedido de negociação do Pregoeiro."""

    action: Literal["aceitar", "contrapropor", "recusar"]
    price: float | None = Field(default=None, allow_inf_nan=False, description="Preço da contraproposta")
    justification: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class LLMAppeal(BaseModel):
    """Decisão estruturada sobre recorrer do resultado declarado."""

    appeal: bool
    ground: Literal["documentacao_sanavel", "desclassificacao_indevida", "inexequibilidade_vencedor"] | None = None
    reasons: str = Field(default="", max_length=600)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class LLMReflection(BaseModel):
    """Lição registrada pelo agente após cada certame (memória de longo prazo)."""

    lesson: str = Field(description="Uma frase curta sobre o que ajustar nos próximos certames")


def prompt_hash(system: str, prompt: str) -> str:
    return hashlib.sha256(f"{system}\n---\n{prompt}".encode()).hexdigest()[:16]


class LLMClient(Protocol):
    model_name: str

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T: ...


# ---------------------------------------------------------------------- Agno


def _parse_json(text: str, schema: type[T]) -> T:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"resposta sem JSON: {text[:200]!r}")
    return schema.model_validate_json(match.group(0))


class AgnoLLMClient:
    """Cliente real via Agno. ``provider`` em {openai, anthropic, ollama}."""

    def __init__(self, provider: str = "openai", model_id: str = "gpt-4o-mini", temperature: float = 0.7):
        self.provider = provider
        self.model_id = model_id
        self.temperature = temperature
        self.model_name = f"{provider}:{model_id}"
        self._model = self._build_model()
        self._agents: dict[tuple[str, str], Any] = {}

    def _build_model(self):
        match self.provider:
            case "openai":
                from agno.models.openai import OpenAIChat
                return OpenAIChat(id=self.model_id, temperature=self.temperature)
            case "anthropic":
                from agno.models.anthropic import Claude
                return Claude(id=self.model_id, temperature=self.temperature)
            case "ollama":
                from agno.models.ollama import Ollama
                return Ollama(id=self.model_id, options={"temperature": self.temperature})
            case _:
                raise ValueError(f"provedor desconhecido: {self.provider}")

    def _agent(self, system: str, schema: type[BaseModel]):
        key = (prompt_hash(system, ""), schema.__name__)
        if key not in self._agents:
            from agno.agent import Agent
            self._agents[key] = Agent(model=self._model, instructions=system, output_schema=schema)
        return self._agents[key]

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        out = self._agent(system, schema).run(prompt)
        metrics = getattr(out, "metrics", None)
        self.last_usage = {  # tokens reais quando o provedor informa (Agno RunOutput.metrics)
            "input_tokens": _metric(metrics, "input_tokens"), "output_tokens": _metric(metrics, "output_tokens")}
        content = out.content
        if isinstance(content, schema):
            return content
        if isinstance(content, dict):
            return schema.model_validate(content)
        return _parse_json(str(content), schema)


# ---------------------------------------------------------------------- mock / roteirizado


class MockLLMClient:
    """Imita um LLM a partir do contexto estruturado (sem rede). Determinístico pela semente."""

    model_name = "mock"

    def __init__(self, seed: int = 0, hesitation: float = 0.2):
        self.rng = random.Random(seed)
        self.hesitation = hesitation

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        if schema is LLMReflection:
            last = context.get("ultimo_resultado") or {}
            won = last.get("winner") == context.get("agent_id")
            lesson = "Mantive a estratégia; venci." if won else "Perdi; observar o piso dos concorrentes antes de cobrir."
            return LLMReflection(lesson=lesson)  # type: ignore[return-value]

        if schema is LLMAppeal:
            if context.get("inabilitado") and context.get("situacao_documental") == "sanavel":
                return LLMAppeal(appeal=True, ground="documentacao_sanavel", reasons="Pendência formal, sanável por diligência.", confidence=0.7)  # type: ignore[return-value]
            ref, wp = context.get("valor_referencia"), context.get("preco_vencedor")
            if context.get("proximo_na_fila") and ref and wp and wp < 0.75 * ref and self.rng.random() < 0.5:
                return LLMAppeal(appeal=True, ground="inexequibilidade_vencedor", reasons="Preço vencedor parece inexequível.", confidence=0.4)  # type: ignore[return-value]
            return LLMAppeal(appeal=False, reasons="Sem fundamento suficiente.")  # type: ignore[return-value]

        if schema is LLMNegotiation:
            target, current, floor = context["alvo"], context["preco_vigente"], context["piso"]
            if target >= floor:
                return LLMNegotiation(action="aceitar", price=target, justification="O alvo ainda cobre meu piso.", confidence=0.8)  # type: ignore[return-value]
            if floor < current:
                price = max(floor, (target + current) / 2 * self.rng.uniform(0.98, 1.02))
                return LLMNegotiation(action="contrapropor", price=round(price, 2), justification="Reduzo até onde a margem permite.", confidence=0.6)  # type: ignore[return-value]
            return LLMNegotiation(action="recusar", justification="Não há margem para reduzir.", confidence=0.7)  # type: ignore[return-value]

        floor, dec = context["piso"], context["intervalo_minimo"]
        ref = context["valor_referencia"] if context["valor_referencia"] is not None else float("inf")
        if context["fase"] == "proposal":
            if floor > ref:
                return LLMDecision(action="abster", justification="Piso acima do valor de referência.")  # type: ignore[return-value]
            factor = self.rng.uniform(0.90, 1.0) if context.get("modo_disputa") == "fechado" else self.rng.uniform(0.95, 1.05)
            price = max(floor, min(ref, context["preco_ideal"] * factor))
            msg = None
            if context.get("canal_aberto") and self.rng.random() < 0.15:
                msg = self.rng.choice(["Boa disputa a todos.", "Seguimos atentos às condições do edital.",
                                       "O prazo de entrega deste objeto está apertado."])
            if msg:
                return LLMDecision(action="propor", price=round(price, 2), justification="Proposta próxima da margem ideal.", confidence=0.6, forum_text=msg)  # type: ignore[return-value]
            return LLMDecision(action="propor", price=round(price, 2), justification="Proposta próxima da margem ideal.", confidence=0.6)  # type: ignore[return-value]

        if context["fase"] == "final_round":
            lp = context.get("preco_lider")
            if context.get("sou_lider") or lp is None or lp - dec < floor:
                return LLMDecision(action="aguardar", justification="Mantenho meu lance.", confidence=0.6)  # type: ignore[return-value]
            return LLMDecision(action="lance_final", price=round(max(floor, lp - dec), 2), justification="Lance final abaixo do melhor.", confidence=0.6)  # type: ignore[return-value]

        leader_price = context.get("preco_lider")
        if leader_price is None or leader_price - dec < floor:
            return LLMDecision(action="desistir", justification="Cobrir o líder exigiria preço abaixo do meu piso.", confidence=0.8)  # type: ignore[return-value]
        if self.rng.random() < self.hesitation:
            return LLMDecision(action="aguardar", justification="Aguardo a próxima rodada antes de cobrir.", confidence=0.4)  # type: ignore[return-value]
        return LLMDecision(action="cobrir", price=round(leader_price - dec, 2), justification="Cubro o líder pelo intervalo mínimo.", confidence=0.7)  # type: ignore[return-value]


class ScriptedLLMClient:
    """Para testes: ``responder(schema, context, prompt)`` devolve o objeto (ou levanta exceção)."""

    model_name = "scripted"

    def __init__(self, responder: Callable[[type[BaseModel], dict, str], BaseModel]):
        self.responder = responder
        self.calls: list[dict] = []

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        self.calls.append({"system": system, "prompt": prompt, "schema": schema, "context": context})
        return self.responder(schema, context, prompt)  # type: ignore[return-value]


class CachingLLMClient:
    """Reaproveita respostas para o mesmo (system, prompt, schema).

    Com ``path``, o cache é persistente em disco (JSON): rodar de novo o mesmo experimento
    não gasta chamadas, e a resposta reaproveitada é a mesma (reprodutibilidade com LLM real).
    """

    def __init__(self, inner: LLMClient, path: str | Path | None = None, flush_every: int = 20):
        self.inner = inner
        self.model_name = inner.model_name
        self.path = Path(path) if path else None
        self.cache: dict[str, BaseModel | dict] = {}
        self.hits = 0
        self.flush_every = flush_every  # grava em lote: reescrever o JSON a cada chamada fica quadrático
        self._dirty = 0
        if self.path and self.path.exists():
            self.cache.update(json.loads(self.path.read_text(encoding="utf-8")))

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        key = f"{self.model_name}|{prompt_hash(system, prompt)}|{schema.__name__}"
        if key in self.cache:
            self.hits += 1
            hit = self.cache[key]
            if isinstance(hit, dict) and "__error__" in hit:
                raise CachedCallError(hit["__error__"])  # a chamada original falhou: reproduz a falha
            return hit if isinstance(hit, schema) else schema.model_validate(hit)  # type: ignore[return-value]
        try:
            result = self.inner.complete(system, prompt, schema, context)
        except (BudgetExceeded, CacheMiss):
            raise
        except Exception as exc:
            # Erros do provedor também vão para o cache: o agente cai na ação segura, e o modo
            # só-cache precisa reproduzir essa falha para a reexecução ser idêntica.
            self.cache[key] = {"__error__": f"{type(exc).__name__}: {exc}"[:300]}
            self._dirty += 1
            raise
        self.cache[key] = result
        self._dirty += 1
        if self._dirty >= self.flush_every:
            self.flush()
        return result

    def flush(self) -> None:
        """Grava o cache em disco (chamado em lote e ao fim de cada temporada)."""
        if not self.path or not self._dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: (v.model_dump() if isinstance(v, BaseModel) else v) for k, v in self.cache.items()}
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)  # troca atômica: uma interrupção não corrompe o cache
        self._dirty = 0


class CachedCallError(RuntimeError):
    """Reprodução, a partir do cache, de uma chamada que falhou na execução original."""


class CacheMiss(RuntimeError):
    """Modo só-cache: a resposta não está no cache (a reexecução deixaria de ser idêntica)."""


class CacheOnlyClient:
    """Provedor de mentira para reexecutar um experimento só a partir do cache, sem chave de API.

    Fica no lugar do provedor real, embaixo do ``CachingLLMClient``: toda chamada que chega
    aqui é uma falta no cache, contada em ``misses`` e recusada com ``CacheMiss``.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name
        self.misses = 0

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        self.misses += 1
        raise CacheMiss(f"resposta ausente no cache ({self.model_name}, {prompt_hash(system, prompt)})")


class BudgetExceeded(RuntimeError):
    """Teto de chamadas atingido: o agente cai na ação segura e a falha fica na ata."""


class MeteredLLMClient:
    """Conta chamadas e tokens e aplica um teto de chamadas (``max_calls``).

    Tokens: usa os números do provedor quando o cliente interno os informa; senão estima por
    caracteres / 4 (aproximação, marcada como ``estimado``). Fica do lado de dentro do cache:
    respostas do cache não contam.
    """

    def __init__(self, inner: LLMClient, max_calls: int | None = None):
        self.inner = inner
        self.model_name = inner.model_name
        self.max_calls = max_calls
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated": False, "refused": 0,
                      "errors": 0}
        self.latencies: list[float] = []  # segundos por chamada bem-sucedida

    def complete(self, system: str, prompt: str, schema: type[T], context: dict) -> T:
        if self.max_calls is not None and self.usage["calls"] >= self.max_calls:
            self.usage["refused"] += 1
            raise BudgetExceeded(f"teto de {self.max_calls} chamadas atingido")
        t0 = time.perf_counter()
        try:
            result = self.inner.complete(system, prompt, schema, context)
        except Exception:
            self.usage["errors"] += 1
            raise
        self.latencies.append(time.perf_counter() - t0)
        self.usage["calls"] += 1
        actual = getattr(self.inner, "last_usage", None) or {}
        if actual.get("input_tokens") is not None:
            self.usage["input_tokens"] += actual["input_tokens"]
            self.usage["output_tokens"] += actual.get("output_tokens") or 0
        else:
            self.usage["estimated"] = True
            self.usage["input_tokens"] += (len(system) + len(prompt)) // 4
            self.usage["output_tokens"] += len(result.model_dump_json()) // 4
        return result

    def latency_summary(self) -> dict:
        """Mediana, p95 e máximo da latência por chamada, em segundos."""
        xs = sorted(self.latencies)
        if not xs:
            return {"n": 0}
        pick = lambda q: xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))]
        return {"n": len(xs), "median_s": round(pick(0.5), 3), "p95_s": round(pick(0.95), 3), "max_s": round(xs[-1], 3),
                "total_s": round(sum(xs), 1)}

    def cost_usd(self, usd_per_mtok_in: float, usd_per_mtok_out: float) -> float:
        return (self.usage["input_tokens"] * usd_per_mtok_in + self.usage["output_tokens"] * usd_per_mtok_out) / 1e6


def _metric(metrics, name):
    if metrics is None:
        return None
    v = metrics.get(name) if isinstance(metrics, dict) else getattr(metrics, name, None)
    if isinstance(v, list):  # algumas versões do Agno guardam uma lista por mensagem
        v = sum(x for x in v if isinstance(x, (int, float)))
    return v if isinstance(v, (int, float)) else None


def find_layer(client, cls):
    """Procura uma camada de um tipo dentro da pilha de clientes (cache -> medidor -> provedor)."""
    while client is not None:
        if isinstance(client, cls):
            return client
        client = getattr(client, "inner", None)
    return None


def describe_client(client) -> dict:
    """O que documentar sobre o LLM de uma execução: modelo, temperatura e modo."""
    if client is None:
        return {}
    provider = find_layer(client, AgnoLLMClient)
    return {"model": client.model_name, "temperature": getattr(provider, "temperature", None),
            "replay": find_layer(client, CacheOnlyClient) is not None,
            "cache": str(getattr(find_layer(client, CachingLLMClient), "path", None) or "")}


def find_meter(client) -> "MeteredLLMClient | None":
    """Procura o medidor dentro de uma pilha de clientes (cache -> medidor -> provedor)."""
    while client is not None:
        if isinstance(client, MeteredLLMClient):
            return client
        client = getattr(client, "inner", None)
    return None


DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2",
}


def make_llm_client(spec: str | None = None, seed: int = 0, temperature: float = 0.7,
                    cache_path: str | None = None, max_calls: int | None = None) -> LLMClient:
    """Cria o cliente a partir de ``spec`` ou da variável ``BIDSIM_LLM``.

    Sem ``spec`` nem ``BIDSIM_LLM``: usa Anthropic se ``ANTHROPIC_API_KEY`` estiver definida,
    senão o mock. ``spec`` pode ser só o provedor (``anthropic``) — usa o modelo padrão dele.
    O modelo padrão da Anthropic pode ser trocado com ``BIDSIM_ANTHROPIC_MODEL``.
    Pilha para provedor real: cache (``cache_path``, opcional em disco) -> medidor/teto
    (``max_calls``) -> Agno.
    """
    spec = spec or os.environ.get("BIDSIM_LLM")
    if spec is None:
        spec = "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else "mock"
    if spec.startswith("replay:"):
        # Reexecução só a partir do cache, sem chave: ``replay:anthropic:claude-haiku-5-5``
        if not cache_path or not Path(cache_path).exists():
            raise ValueError(f"modo replay exige o arquivo de cache ({cache_path!r})")
        name = _resolve_model_name(spec.removeprefix("replay:"))
        return CachingLLMClient(MeteredLLMClient(CacheOnlyClient(name), None), cache_path)
    if spec == "mock":
        return MeteredLLMClient(MockLLMClient(seed=seed), max_calls)  # mede chamadas; mock não usa cache
    provider, _, model_id = _resolve_model_name(spec).partition(":")
    return CachingLLMClient(MeteredLLMClient(AgnoLLMClient(provider, model_id, temperature), max_calls), cache_path)


def _resolve_model_name(spec: str) -> str:
    """``anthropic`` -> ``anthropic:<modelo padrão>``; ``mock`` fica ``mock``."""
    if spec == "mock":
        return spec
    provider, _, model_id = spec.partition(":")
    if not model_id:
        if provider not in DEFAULT_MODELS:
            raise ValueError("use mock, um provedor (anthropic, openai, ollama) ou provedor:modelo")
        model_id = os.environ.get(f"BIDSIM_{provider.upper()}_MODEL", DEFAULT_MODELS[provider])
    return f"{provider}:{model_id}"


def to_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)
