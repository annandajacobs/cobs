from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from assistant import agent, evaluation


class Command(BaseCommand):
    help = (
        "Faz as perguntas de avaliação à API do Gemini, com dados fictícios que "
        "não ficam no banco. Cada execução é cobrada."
    )

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="aceita o custo")
        parser.add_argument("--model", default=settings.ASSISTANT_MODEL)
        parser.add_argument(
            "--thinking",
            default=settings.ASSISTANT_THINKING_LEVEL,
            help="minimal, low, medium ou high",
        )
        parser.add_argument(
            "--only", type=int, nargs="+", help="números das perguntas a fazer"
        )

    def handle(self, *args, confirm, model, thinking, only, **options):
        cases = list(enumerate(evaluation.CASES, start=1))
        if only:
            cases = [(number, case) for number, case in cases if number in only]
        if not confirm:
            raise CommandError(
                f"Serão {len(cases)} perguntas pagas ao modelo {model}. "
                "Repita com --confirm para executar."
            )

        client = agent.build_client()
        passed = 0
        tokens = dict.fromkeys(["input", "output", "cached"], 0)
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                username="avaliacao-do-assistente",
                email="avaliacao@assistente.invalid",
            )
            evaluation.seed(user)
            for number, case in cases:
                try:
                    reply = agent.answer(
                        user,
                        [{"role": "user", "content": case.question}],
                        client=client,
                        model=model,
                        thinking_level=thinking,
                    )
                except agent.AssistantError as error:
                    if error.status == 503:  # sem chave ou sem cota
                        raise CommandError(str(error)) from error
                    self.stdout.write(f"{number:2} ERRO  {case.question}: {error}")
                    continue
                for name in tokens:
                    tokens[name] += getattr(reply, f"{name}_tokens")
                problems = evaluation.check(case, reply.text)
                passed += not problems
                status = "FALHA" if problems else "ok   "
                self.stdout.write(f"{number:2} {status} {case.question}")
                if problems:
                    self.stdout.write(f"   {'; '.join(problems)}")
                    self.stdout.write(f"   resposta: {reply.text}")
            transaction.set_rollback(True)

        self.stdout.write(f"\n{passed}/{len(cases)} aprovadas")
        self.stdout.write(f"Tokens: {tokens}")
        self.stdout.write("Confira o custo no painel do Google AI Studio.")
