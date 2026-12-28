# Pracinha em Ação x Horário Kids — ciclo de 30 dias

Uma história só, 30 dias, viva. **Não produzir tudo de uma vez:**
roteiro do arco inteiro escrito, fabricação um dia por vez
(buffer de 3 dias), ajustando gancho/ideia conforme a resposta.
Ao final, produto magnífico, não rascunho. Próxima história só depois.

## Ciclo diário
1. Roteiro do dia (capítulo do arco, já com ajuste do dia anterior).
2. Motor (`novo/kids_pacote.py`): gera cena + contorno pra pintar
   (prompt de coloring page ou `contorno_de_imagem`), monta a página
   no formato do app (quiz/find/sequence/paint) e marca `produzido`.
3. App (`pracinha-kids`): consome `pacote-30-dias.json`
   (`VITE_KIDS_PACOTE_URL` ou `/pacote-30-dias.json`), desbloqueia
   um dia por data, fallback pra história demo sem pacote.
4. Métrica: views/retenção do Kids, comentários KIDS, conclusão
   das atividades no app.
5. Ajuste: `registrar_metrica_e_ajuste` grava métrica e injeta o
   ajuste no roteiro do dia seguinte ainda não produzido.

## Funil adulto
Vídeo fala com o pai, não com a criança: gancho nostalgia
("você lembra como era bom?", "sabe o nome desse desenho?") ->
meio ("já imaginou teu filho consumindo isso no século XXI?") ->
fecho CTA aplicativo comentando KIDS. Trincas giram sem repetir
(`cta_adulto`). DM entrega link do app/hub; venda de adulto nunca
dentro do app infantil.
