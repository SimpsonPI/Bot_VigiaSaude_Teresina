import os
import json
import logging
import httpx
from telegram import Update
from telegram.ext import ContextTypes
from database import supabase
from datetime import datetime, timedelta

# Importa o storage das enquetes locais
try:
    from enquetes_storage import listar_enquetes, calcular_resultado

    ENQUETES_OK = True
except ImportError:
    ENQUETES_OK = False
    logger = logging.getLogger(__name__)
    logger.warning("⚠️ enquetes_storage não encontrado. Contexto de enquetes desativado.")

logger = logging.getLogger(__name__)

ADMIN_ID = int(os.getenv("ADMIN_ID") or os.getenv("ADMIN_CHAT_ID") or "0")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
NOME_ADMIN = os.getenv("NOME_ADMIN", "Sr. Lincoln")

GITHUB_BASE_URL = "https://raw.githubusercontent.com/SimpsonPI/Bot_VigiaSaude_Teresina/main/"

# Lista de tabelas permitidas para a IA consultar
TABELAS_PERMITIDAS = [
    "assinaturas",
    "VigiaSaude_Teresina",
    "pagamentos_pix",
    "lgpd_consentimentos",
    "verificacoes_usuarios",
    "chamados_suporte",
    "enquetes",
    "historico_cadastros",
]

SAUDACOES = [
    "olá",
    "oi",
    "bom dia",
    "boa tarde",
    "boa noite",
    "tudo bem",
    "hello",
    "hey",
    "e aí",
    "como vai",
    "opa",
    "salve",
]

PALAVRAS_CHAVE = [
    "resumo",
    "estatísticas",
    "quantos",
    "dados da tabela",
    "ler arquivo",
    "verificar regulação",
    "minha regulação",
    "total",
    "listar",
    "relatório",
    "vencimento",
    "pagamentos",
    "usuários ativos",
    "inativos",
    "status",
    "consulta",
    "plano",
    "assinatura",
    "bloqueado",
    "pendente",
    "pix",
    "custa",
    "enquete",
    "enquetes",
    "votação",
    "votos",
    "votar",
    "scraper",
    "portal",
    "fms",
    "github",
    "código",
    "função",
]

PALAVRAS_NOVIDADES = [
    "novidades",
    "mudanças recentes",
    "o que mudou",
    "últimas",
    "recentes",
    "novos cadastros",
    "novas regulações",
    "atualizações hoje",
]


async def coletar_contexto_sistema() -> str:
    linhas = []
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    linhas.append(f"DATA/HORA ATUAL: {agora}")

    if ENQUETES_OK:
        try:
            enquetes = listar_enquetes()
            ativas = [e for e in enquetes if e.get("ativa")]
            encerradas = [e for e in enquetes if not e.get("ativa")]
            linhas.append(f"\nENQUETES:")
            linhas.append(f"• Total: {len(enquetes)}")
            linhas.append(f"• Ativas: {len(ativas)}")
            linhas.append(f"• Encerradas: {len(encerradas)}")
            if ativas:
                linhas.append("• Detalhes das ativas:")
                for e in ativas[:5]:
                    r = calcular_resultado(e)
                    linhas.append(f'  - #{e["id"]}: "{e.get("pergunta", "")[:60]}" ({r["total"]} voto(s))')
            else:
                linhas.append("• Nenhuma enquete ativa no momento.")
            if encerradas:
                ult = encerradas[0]
                linhas.append(f'• Última encerrada: #{ult["id"]} — "{ult.get("pergunta", "")[:60]}"')
        except Exception as e:
            logger.error(f"Erro ao coletar enquetes: {e}")
            linhas.append("ENQUETES: erro ao carregar.")

    for tabela in ["assinaturas", "VigiaSaude_Teresina", "pagamentos_pix"]:
        try:
            res = supabase.table(tabela).select("*", count="exact").execute()
            total = res.count if hasattr(res, "count") and res.count is not None else len(res.data or [])
            linhas.append(f"\nTABELA {tabela.upper()}: {total} registro(s).")
            if tabela == "assinaturas":
                res_ativos = supabase.table("assinaturas").select("*", count="exact").eq("status", "ativo").execute()
                total_ativos = (
                    res_ativos.count
                    if hasattr(res_ativos, "count") and res_ativos.count is not None
                    else len(res_ativos.data or [])
                )
                linhas.append(f"• Ativas: {total_ativos}")
        except Exception as e:
            logger.error(f"Erro ao coletar {tabela}: {e}")

    return "\n".join(linhas)


async def obter_conhecimento() -> str:
    conhecimento = ""
    try:
        url = f"{GITHUB_BASE_URL}conhecimento.md"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            if response.status_code == 200:
                conhecimento = response.text[:3000]
    except Exception as e:
        logger.error(f"Erro ao ler arquivo de conhecimento: {e}")
    return conhecimento


async def chamar_groq(system_prompt: str, user_message: str) -> str:
    if not GROQ_API_KEY:
        return "❌ GROQ_API_KEY não configurada."
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
        "temperature": 0.2,
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error(f"Erro ao chamar Groq: {e}")
        return f"❌ Erro na chamada à IA: {str(e)}"


async def executar_acao_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != 5242040324:
        return
    # print(f"🔥 CHEGOU NO HANDLER DA IA: {update.message.text}", flush=True)
    if not update.message or not update.message.text:
        return

    print(f"🔵 DEBUG IA ADMIN: chamada. _em_fluxo_admin={context.user_data.get('_em_fluxo_admin')}", flush=True)

    em_fluxo = (
        context.user_data.get("_em_fluxo_admin")
        or context.user_data.get("_fluxo_corrigir_ativo")
        or context.user_data.get("_fluxo_excluir_ativo")
    )
    if em_fluxo:
        print(f"🔵 DEBUG IA ADMIN: bloqueada (em fluxo)", flush=True)
        return

    user_text_lower = update.message.text.lower()
    user_message = update.message.text

    if any(saudacao in user_text_lower for saudacao in SAUDACOES):
        prompt_conversa = (
            f"Você é o VS, assistente do {NOME_ADMIN}. Responda de forma amigável e curta. NUNCA invente informações."
        )
        resposta = await chamar_groq(prompt_conversa, user_message)
        try:
            await update.message.reply_text(resposta, parse_mode="Markdown")
        except Exception:
            await update.message.reply_text(resposta, parse_mode=None)
        return

    if any(palavra in user_text_lower for palavra in PALAVRAS_NOVIDADES):
        try:  # <-- O try tem que estar mais para a direita
            from datetime import timezone

            agora = datetime.now(timezone.utc)
            inicio = agora - timedelta(days=1)

            total = 0
            detalhes = []
            # ... resto do código ...

            # Tenta buscar na tabela VigiaSaude_Teresina (coluna atualizado_em)
            try:
                qtd = (
                    supabase.table("VigiaSaude_Teresina")
                    .select("*", count="exact")
                    .gte("atualizado_em", inicio.isoformat())
                    .execute()
                    .count
                    or 0
                )
                if qtd > 0:
                    detalhes.append(f"• 📋 {qtd} nova(s) regulação(ões)")
                total += qtd
            except Exception as e:
                logger.error(f"Erro ao buscar regulações: {e}")

            # Tenta buscar na tabela assinaturas (se tiver created_at)
            try:
                qtd = (
                    supabase.table("assinaturas")
                    .select("*", count="exact")
                    .gte("created_at", inicio.isoformat())
                    .execute()
                    .count
                    or 0
                )
                if qtd > 0:
                    detalhes.append(f"• 👥 {qtd} nova(s) assinatura(s)")
                total += qtd
            except Exception as e:
                logger.error(f"Erro ao buscar assinaturas: {e}")

            # Tenta buscar pagamentos pendentes (se tiver created_at)
            try:
                qtd = (
                    supabase.table("pagamentos_pix")
                    .select("*", count="exact")
                    .gte("created_at", inicio.isoformat())
                    .execute()
                    .count
                    or 0
                )
                if qtd > 0:
                    detalhes.append(f"• 💳 {qtd} novo(s) pagamento(s)")
                total += qtd
            except Exception as e:
                logger.error(f"Erro ao buscar pagamentos: {e}")

            if total == 0:
                resposta_final = "🗒️ <b>Nenhuma novidade registrada nas últimas 24h.</b>"
            else:
                resposta_final = "📬 <b>Novidades das últimas 24h:</b>\n\n" + "\n".join(detalhes)

        except Exception as e:
            logger.error(f"Erro geral ao buscar novidades: {e}")
            resposta_final = "❌ Não consegui buscar as novidades."

        try:
            await update.message.reply_text(resposta_final, parse_mode="HTML")
        except Exception:
            await update.message.reply_text(resposta_final, parse_mode=None)
    return

    if not any(palavra in user_text_lower for palavra in PALAVRAS_CHAVE):
        contexto_sistema = await coletar_contexto_sistema()
        prompt_conversa = (
            f"Você é o VS, assistente EXCLUSIVO do administrador do VigiaSaúde ({NOME_ADMIN}). "
            "Você tem acesso a todo o sistema, banco de dados Supabase, GitHub, scraper e portal FMS. "
            f"CONTEXTO ATUAL DO SISTEMA:\n{contexto_sistema}\n\n"
            "Responda de forma amigável, curta e técnica. NUNCA invente informações."
        )
        resposta = await chamar_groq(prompt_conversa, user_message)
        try:
            await update.message.reply_text(resposta, parse_mode="Markdown")
        except Exception:
            await update.message.reply_text(resposta, parse_mode=None)
        return

    try:
        conhecimento = await obter_conhecimento()
    except Exception as e:
        logger.error(f"Erro ao obter conhecimento: {e}")
        conhecimento = ""

    if not conhecimento:
        conhecimento = (
            "O VigiaSaúde é um serviço independente que monitora regulações de saúde (consultas e exames) "
            "no SUS de Teresina-PI. Ele avisa o usuário quando há mudança no status da regulação. "
            "Planos: Degustação (7 dias grátis), Trimestral (R$ 9,99) e Semestral (R$ 14,99). "
            "Cadastro: Número do SUS, Nome, Celular, Data de nascimento, ID da Regulação, Especialidade e Procedimento."
        )

    contexto_sistema = await coletar_contexto_sistema()

    # 🆕 BUSCA RÁPIDA SE A PERGUNTA FOR SOBRE "QUAL ID" OU "QUEM CADASTROU"
    if any(palavra in user_text_lower for palavra in ["qual id", "quem cadastrou", "último", "ultima", "recente"]):
        try:
            res = (
                supabase.table("VigiaSaude_Teresina")
                .select("chat_id, nome_paciente, numero_reg, atualizado_em")
                .order("atualizado_em", desc=True)
                .limit(5)
                .execute()
            )
            if res.data:
                linhas = ["📋 <b>Últimos cadastros:</b>\n"]
                for r in res.data:
                    linhas.append(
                        f"• <b>{r.get('nome_paciente')}</b> | ID: {r.get('numero_reg')} | Chat: {r.get('chat_id')}"
                    )
                await update.message.reply_text("\n".join(linhas), parse_mode="HTML")
            else:
                await update.message.reply_text("Nenhum cadastro encontrado no banco.")
            return
        except Exception as e:
            logger.error(f"Erro na busca rápida: {e}")
            await update.message.reply_text("❌ Erro ao buscar os últimos cadastros.")
            return

    prompt_deteccao = (
        f"Você é o VS, assistente do {NOME_ADMIN}. Identifique a ação que o usuário deseja executar. "
        "Responda APENAS com um JSON válido: "
        '{"acao": "consultar" | "ler_arquivo" | "resumo", '
        '"tabela": "nome_da_tabela", '
        '"filtros": {"campo": "valor"}, '
        '"ordem": {"campo": "data_cadastro", "desc": true}, '
        '"limite": 10} '
        f"Tabelas disponíveis: {', '.join(TABELAS_PERMITIDAS)}. "
        "Use a ação 'consultar' para QUALQUER pergunta sobre dados (ex: quem cadastrou, qual id, quantos, etc). "
        "Use 'resumo' para perguntas gerais sobre o sistema. "
        "Se não souber, retorne {'acao': 'resumo'}."
    )

    resposta_ia = await chamar_groq(prompt_deteccao, user_message)

    try:
        data = json.loads(resposta_ia)
        acao = data.get("acao", "resumo")
        tabela = data.get("tabela", "")
        filtros = data.get("filtros", {})
        ordem = data.get("ordem", {})
        limite = data.get("limite", 20)
        arquivo = data.get("arquivo", "")

        if tabela and tabela not in TABELAS_PERMITIDAS:
            tabela = "assinaturas"

        dados_brutos = ""

        if acao == "consultar":
            try:
                query = supabase.table(tabela).select("*")

                # Aplica filtros se a IA decidiu
                if filtros:
                    for campo, valor in filtros.items():
                        query = query.eq(campo, valor)

                # Aplica ordenação se a IA decidiu
                if ordem and "campo" in ordem:
                    query = query.order(ordem["campo"], desc=ordem.get("desc", False))

                # Aplica limite
                query = query.limit(limite)

                res = query.execute()
                dados_brutos = json.dumps(res.data, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.error(f"Erro ao consultar tabela {tabela}: {e}")
                dados_brutos = f"Erro: {str(e)}"

        elif acao == "ler_arquivo":
            try:
                url = f"{GITHUB_BASE_URL}{arquivo}"
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.get(url)
                    if response.status_code == 200:
                        dados_brutos = response.text[:3000]
                    else:
                        dados_brutos = f"Arquivo não encontrado (status {response.status_code})."
            except Exception as e:
                logger.error(f"Erro ao ler arquivo: {e}")
                dados_brutos = f"Erro: {str(e)}"

        elif acao == "resumo":
            try:
                total_assinaturas = supabase.table("assinaturas").select("*", count="exact").execute().count
                total_regulacoes = supabase.table("VigiaSaude_Teresina").select("*", count="exact").execute().count
                total_pix_pendentes = (
                    supabase.table("pagamentos_pix").select("*", count="exact").eq("status", "pending").execute().count
                )
                dados_brutos = f"Total assinaturas: {total_assinaturas}. Total regulações: {total_regulacoes}. Pagamentos pendentes: {total_pix_pendentes}."
            except Exception as e:
                logger.error(f"Erro ao gerar resumo: {e}")
                dados_brutos = f"Erro: {str(e)}"

        prompt_formatacao = (
            f"Você é o VS, assistente do {NOME_ADMIN}. "
            f"O usuário perguntou: '{user_message}'.\n\n"
            f"Eu consultei o banco de dados e obtive estes dados brutos:\n{dados_brutos}\n\n"
            f"CONTEXTO ATUAL DO SISTEMA:\n{contexto_sistema}\n\n"
            f"CONHECIMENTO DO SISTEMA:\n{conhecimento}\n\n"
            "Sua tarefa é ler os dados brutos e responder à pergunta do usuário de forma clara e direta. "
            "Use o bom senso. Se os dados brutos estiverem em formato JSON, extraia as informações e apresente de forma legível. "
            "Se os dados estiverem vazios, diga que não encontrou a informação. NUNCA invente dados."
        )
        resposta_final = await chamar_groq(prompt_formatacao, "Responda a pergunta.")

    except json.JSONDecodeError:
        prompt_formatacao = (
            f"Você é o VS, assistente do {NOME_ADMIN}. "
            f"O usuário pediu: '{user_message}'.\n\n"
            f"CONTEXTO ATUAL DO SISTEMA:\n{contexto_sistema}\n\n"
            f"CONHECIMENTO DO SISTEMA:\n{conhecimento}\n\n"
            "Responda de forma amigável e curta usando o contexto acima. NUNCA invente informações."
        )
        resposta_final = await chamar_groq(prompt_formatacao, "Responda a pergunta.")

    try:
        await update.message.reply_text(resposta_final, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Erro ao enviar resposta com Markdown: {e}")
        await update.message.reply_text(resposta_final, parse_mode=None)
