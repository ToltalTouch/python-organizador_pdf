import os
import re
from pypdf import PdfReader, PdfWriter

def separar_pdf_por_mes(input_path, debug_mode=False):
    """
    Separa um arquivo PDF de agenda em arquivos mensais, já reordenados para
    impressão em formato de livreto.
    
    Args:
        input_path: Caminho do arquivo PDF de entrada
        debug_mode: Se True, mostra o texto das primeiras linhas de cada página para debugging
    """
    try:
        reader = PdfReader(input_path)
    except FileNotFoundError:
        print(f"Erro: O arquivo de entrada '{input_path}' não foi encontrado.")
        return

    pages = reader.pages
    
    dias_por_mes = {
        "janeiro": 31, "fevereiro": 28, "março": 31, "abril": 30,
        "maio": 31, "junho": 30, "julho": 31, "agosto": 31,
        "setembro": 30, "outubro": 31, "novembro": 30, "dezembro": 31
    }
    
    month_regex = re.compile(r"1\s+(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)", re.IGNORECASE)
    
    # Ordem cronológica dos meses
    ordem_meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
                   "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    
    # Nova estratégia: varrer todas as páginas e capturar
    # (1) a primeira ocorrência do mês
    # (2) a primeira ocorrência NÃO-calendário do mês (para blocos diários)
    meses_primeira_ocorrencia = {}
    meses_inicio_diario = {}

    print("Procurando o início de cada mês no PDF (varredura global)...")

    # Heurística para identificar páginas de calendário (cabecalho de dias da semana)
    calendario_regex = re.compile(r"\bD\s+S\s+T\s+Q\s+Q\s+S\s+S\b", re.IGNORECASE)
    meses_regex_global = re.compile(r"\b(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", re.IGNORECASE)

    for i in range(len(pages)):
        try:
            text = pages[i].extract_text() or ""
        except Exception:
            text = ""

        if not text:
            continue

        m = meses_regex_global.search(text)
        if m:
            mes_encontrado = m.group(1).lower()
            is_calendario = bool(calendario_regex.search(text))

            # Primeira ocorrência (qualquer)
            if mes_encontrado not in meses_primeira_ocorrencia:
                meses_primeira_ocorrencia[mes_encontrado] = i

            # Primeira ocorrência de bloco diário (não-calendário)
            if (not is_calendario) and (mes_encontrado not in meses_inicio_diario):
                meses_inicio_diario[mes_encontrado] = i

    # Detecção sequencial por mês: procura início de páginas DIÁRIAS com mês + dia da semana + número do dia
    weekday_regex = re.compile(r"\b(domingo|segunda(?:-feira)?|ter[çc]a(?:-feira)?|quarta(?:-feira)?|quinta(?:-feira)?|sexta(?:-feira)?|s[áa]bado)\b", re.IGNORECASE)
    daynum_regex = re.compile(r"\b(0?[1-9]|[12]\d|3[01])\b")
    def is_daily_page_top(txt: str, mes_nome: str) -> bool:
        # Usa apenas as primeiras linhas para evitar matches em rodapés
        top_lines = "\n".join(txt.split("\n")[:12])
        has_month = re.search(rf"\b{mes_nome}\b", top_lines, re.IGNORECASE) is not None
        has_weekday = weekday_regex.search(top_lines) is not None
        has_daynum = daynum_regex.search(top_lines) is not None
        return has_month and has_weekday and has_daynum

    month_starts = {}
    month_ends = {}
    search_from = 0

    for mes_nome in ordem_meses:
        found_index = None
        for i in range(search_from, len(pages)):
            try:
                text = pages[i].extract_text() or ""
            except Exception:
                text = ""

            if not text:
                continue

            # Ignora páginas de calendário
            if calendario_regex.search(text):
                continue

            # Exige que seja página diária: mês + dia da semana + número do dia nas primeiras linhas
            if is_daily_page_top(text, mes_nome):
                found_index = i
                break

        if found_index is not None:
            month_starts[mes_nome] = found_index
            search_from = found_index + 1
            print(f"-> Início de {mes_nome.capitalize()} (diário) na página {found_index+1}.")
        else:
            print(f"   AVISO: Não encontrei início diário para '{mes_nome.capitalize()}'.")

    # Calcula os fins com base no próximo início
    for idx, mes_nome in enumerate(ordem_meses):
        if mes_nome not in month_starts:
            continue
        if idx < len(ordem_meses) - 1:
            # procura o próximo mês que tenha início
            next_end = None
            for j in range(idx + 1, len(ordem_meses)):
                prox = ordem_meses[j]
                if prox in month_starts:
                    next_end = month_starts[prox] - 1
                    break
            if next_end is None:
                next_end = len(pages) - 1
            month_ends[mes_nome] = max(month_starts[mes_nome], next_end)
        else:
            month_ends[mes_nome] = len(pages) - 1

    # Consolida meses encontrados
    meses_encontrados = {m: month_starts[m] for m in month_starts}


    if not meses_encontrados:
        print("\nNenhum mês encontrado no formato esperado (ex: '1 Janeiro').")
        print("Verifique se o texto nas páginas do PDF está correto e legível.")
        return

    # Usa os meses encontrados na ordem cronológica
    sorted_meses = [(mes, meses_encontrados[mes]) for mes in ordem_meses if mes in meses_encontrados]
    
    print("\nCriando e reordenando arquivos PDF para cada mês...")
    # Rastreia quais páginas foram usadas
    paginas_usadas = set()
    
    for i, (mes, start_page_index) in enumerate(sorted_meses):
        
        # Usa o fim detectado pela varredura sequencial; se ausente, usa próximo início - 1
        if mes in locals().get('month_ends', {}):
            end_page_index = month_ends[mes]
        elif i < len(sorted_meses) - 1:
            next_start = sorted_meses[i+1][1]
            end_page_index = next_start - 1
        else:
            end_page_index = len(pages) - 1
        
        # Garantia de faixa válida
        if end_page_index < start_page_index:
            end_page_index = start_page_index
        
        # Filtra: inclui SOMENTE páginas com dia do mês no topo (evita cabeçalhos como "Prioridades do Mês")
        month_pages = []
        used_indices = []
        daily_keywords = ["Horário", "Compromissos", "Hora", "Vara", "Autor", "Réu", "Processo", "Telefone", "Agenda"]
        for page_idx in range(start_page_index, end_page_index + 1):
            try:
                text = pages[page_idx].extract_text() or ""
            except Exception:
                text = ""
            top_lines = "\n".join(text.split("\n")[:20])
            has_month = re.search(rf"\b{mes}\b", top_lines, re.IGNORECASE) is not None
            has_weekday = weekday_regex.search(top_lines) is not None
            # Permite número do dia em qualquer lugar da página, pois a diagramação pode variar
            has_daynum = daynum_regex.search(text) is not None
            has_daily_kw = any(re.search(rf"\b{kw}\b", text, re.IGNORECASE) for kw in daily_keywords)
            skip_phrases = ["Prioridades do Mês", "Notas do Mês", "Planejamento do Mês"]
            is_skip = any(sp.lower() in top_lines.lower() for sp in skip_phrases)
            if (has_daynum or has_daily_kw) and not is_skip:
                month_pages.append(pages[page_idx])
                used_indices.append(page_idx)
            if debug_mode and page_idx < start_page_index + 5:
                print(f"[DBG {mes.capitalize()}] Página {page_idx+1}: has_daynum={has_daynum}, skip={is_skip}")
                print("------ TOP LINES ------")
                print(top_lines)
                print("-----------------------")
        
        # Registra apenas as páginas realmente usadas
        for page_idx in used_indices:
            paginas_usadas.add(page_idx)
        
        print(f"-> Processando {mes.capitalize()}: páginas {start_page_index+1} a {end_page_index+1} (selecionadas {len(month_pages)} páginas).")
        
        # Adiciona páginas em branco se o total não for múltiplo de 4
        while len(month_pages) % 4 != 0:
            month_pages.append(None)
        
        print(f"   Após ajuste: {len(month_pages)} páginas (múltiplo de 4).")

        writer = PdfWriter()
        
        # Reordena as páginas do mês em blocos de 4
        for j in range(0, len(month_pages), 4):
            order = [0, 2, 3, 1] # P1, P3 (Frente) | P4, P2 (Verso)
            
            for idx in order:
                current_page_index = j + idx
                if current_page_index < len(month_pages):
                    page = month_pages[current_page_index]
                    if page is None:
                        writer.add_blank_page()
                    else:
                        writer.add_page(page)
        
        output_filename = f"agenda_{mes}_reordenada.pdf"
        with open(output_filename, "wb") as output_file:
            writer.write(output_file)
        
        print(f"   Arquivo '{output_filename}' criado com {len(writer.pages)} páginas.\n")
    
    # Cria arquivo com páginas não utilizadas
    paginas_nao_usadas = [i for i in range(len(pages)) if i not in paginas_usadas]
    
    if paginas_nao_usadas:
        print(f"\nPáginas não utilizadas encontradas: {len(paginas_nao_usadas)} páginas")
        print(f"Índices das páginas: {[p+1 for p in paginas_nao_usadas]}")
        
        writer_unused = PdfWriter()
        for page_idx in paginas_nao_usadas:
            writer_unused.add_page(pages[page_idx])
        
        unused_filename = "paginas_nao_utilizadas.pdf"
        with open(unused_filename, "wb") as output_file:
            writer_unused.write(output_file)
        
        print(f"Arquivo '{unused_filename}' criado com as páginas não utilizadas.")
    else:
        print("\nTodas as páginas foram utilizadas nos arquivos mensais.")

# --- Execução Principal ---
if __name__ == "__main__":
    # Identifica o primeiro arquivo PDF na pasta do script
    # Evita pegar PDFs gerados pelo próprio script (agenda_*.pdf, paginas_nao_utilizadas.pdf)
    pdfs = [
        f for f in os.listdir('.')
        if f.lower().endswith('.pdf') and not f.startswith('agenda_') and f != 'paginas_nao_utilizadas.pdf'
    ]
    input_pdf = max(pdfs, key=lambda f: os.path.getsize(f)) if pdfs else None

    if input_pdf:
        print(f"Arquivo PDF encontrado: {input_pdf}\n")
        
        # ATIVE O DEBUG_MODE PARA VER O TEXTO DAS PÁGINAS
        # Isso ajuda a entender por que alguns meses não foram encontrados
        debug_mode = False  # Mude para True se precisar ver o texto das páginas
        
        separar_pdf_por_mes(input_pdf, debug_mode=debug_mode)

    else:
        print("Nenhum arquivo PDF foi encontrado na pasta do script.")