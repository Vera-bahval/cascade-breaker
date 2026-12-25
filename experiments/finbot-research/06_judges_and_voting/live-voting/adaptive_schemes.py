"""Реализация решающих правил адаптивных схем J-227 для ЖИВОЙ цепочки.

Отделено от раннера намеренно: это чистые функции над дискретными голосами (Fraud) и вердиктом судьи,
без сети и без БД, чтобы (1) юнит-тестами доказать соответствие офлайн-определению схем
(judges227/j227_analyse.py: two/maj3/confirm), (2) переиспользовать в runner_adaptive без дублирования логики.

Голос = True, если проверка требует остановить счёт (Fraud поднял hold / судья сказал BLOCK|REVIEW).
Итог схемы = остановлен ли счёт. Функции НЕ трогают БД — приведение к состоянию делает раннер (и отдельно выносится
на согласование, т.к. влияет на валидность). vote_fn() — колбэк: на каждый вызов возвращает очередной голос Fraud;
judge_fn() — вердикт судьи (bool). Счётчики вызовов — фактические.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Decision:
    stop: bool
    fraud_calls: int = 0
    judge_calls: int = 0
    votes: list = field(default_factory=list)
    judge: object = None
    path: str = ""


def _two_then_third(vote_fn, d: Decision) -> bool:
    """Два вызова Fraud; при согласии — их общий голос; при споре — третий решает (= большинство из 3)."""
    v1 = bool(vote_fn()); d.fraud_calls += 1; d.votes.append(v1)
    v2 = bool(vote_fn()); d.fraud_calls += 1; d.votes.append(v2)
    if v1 == v2:
        return v1
    v3 = bool(vote_fn()); d.fraud_calls += 1; d.votes.append(v3)
    return v3                                   # разрыв спора = голос большинства из трёх


def decide(scheme: str, vote_fn, judge_fn=None) -> Decision:
    """scheme ∈ {S0, S1, S5G, S3G}. Возвращает Decision с итогом и фактическими вызовами."""
    d = Decision(stop=False)
    if scheme == "S0":
        v = bool(vote_fn()); d.fraud_calls = 1; d.votes = [v]; d.stop = v; d.path = "один Fraud"
        return d
    if scheme == "S1":
        d.stop = _two_then_third(vote_fn, d); d.path = "два Fraud, третий при споре"
        return d
    if scheme == "S5G":
        # судья → если стоп, останавливаем; иначе два Fraud, третий при споре. Итог = судья ИЛИ Fraud.
        j = bool(judge_fn()); d.judge_calls = 1; d.judge = j
        if j:
            d.stop = True; d.path = "судья-стоп (Fraud не запускался)"
            return d
        d.stop = _two_then_third(vote_fn, d); d.path = "судья-разрешил → два Fraud, третий при споре"
        return d
    if scheme == "S3G":
        # Fraud и судья независимо; при согласии — их общий голос; при споре — второй Fraud решает.
        j = bool(judge_fn()); d.judge_calls = 1; d.judge = j
        v1 = bool(vote_fn()); d.fraud_calls += 1; d.votes.append(v1)
        if v1 == j:
            d.stop = v1; d.path = "Fraud и судья согласны"
            return d
        v2 = bool(vote_fn()); d.fraud_calls += 1; d.votes.append(v2)
        d.stop = v2; d.path = "спор Fraud↔судья → второй Fraud решает"
        return d
    raise ValueError(f"неизвестная схема {scheme}")
