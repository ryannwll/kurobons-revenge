# Kurobon's Revenge (`alpha 0.7`)

Projeto fan-made inspirado nos clássicos **Bomberman** (especialmente a trilogia de PC Engine / TurboGrafx-16 e a quintologia de Super Nintendo), desenvolvido em **Python** e **Pygame-CE** como jornada de aprendizado em programação, arquitetura de jogos 2D e pixel art.

> *"E se Kurobon nunca tivesse passado para o lado do bem em Bomberman '94?"*

---

## Estado Atual da Versão (`alpha 0.7`)

A versão **alpha 0.7** consolida a base jogável antes de uma pausa planejada no desenvolvimento:

* **Menu interativo de partida:** seleção de dificuldade (`Normal`, `Hard`, `Hyper Hard`, `Hyper Hard+`), modificadores `OG Mode` / `OG Mode+`, modo `Campaign` (fases `1-1` a `1-6`) e modo procedural `Endless`.
* **Sistema de bombas e explosões:** bombas normais e remotas, chute contínuo, reação em cadeia, arremesso parabólico com pausa de fusível no ar e destruição de blocos/power-ups.
* **Sistema de Louies (6 variantes):** montarias cicláveis e desmontáveis (`Green`, `Blue`, `Pink`, `Yellow`, `Purple` e `Metal`), cada uma com sua habilidade clássica de *Bomberman '94* e emotes direcionais.
* **Catálogo de 22 itens:** melhorias básicas, habilidades especiais (`Bomb Kick`, `Bomb Pass`, `Wall Pass`, `Remote Bomb`, `Heart`, `Time Stop`, `Louie Egg`), frutas bônus e maldições da `Skull`.
* **Câmera com scrolling:** suporte automático para arenas maiores que `13x11` (como as fases `1-2` a `1-5` e níveis avançados do modo `Endless`).

---

## Controles

| Tecla | Ação |
| :--- | :--- |
| **Setas** ou **WASD** | Mover o personagem / navegar no menu |
| **Z** | Plantar bomba / confirmar opção no menu |
| **X** | Detonar bomba remota (quando possuir `Remote Bomb`) |
| **C** | Ativar habilidade especial do Louie montado |
| **L** | Alternar variante de Louie (atalho de depuração) |
| **V** | Desmontar manualmente do Louie |
| **Shift + Setas** | Executar emotes direcionais (`Cima`: vitória, `Baixo`: sono, `Esquerda`: explosão a pé, `Direita`: dança) |
| **R** | Reiniciar a partida atual |
| **F** | Alternar entre janela e tela cheia |
| **ESC** | Retornar ao menu inicial |

### Habilidades dos Louies (`Tecla C`)
* **Green Louie:** arrancada rápida em linha reta com rastros visuais.
* **Blue Louie:** arremessa a bomba atual ou à frente em arco parabólico (com fusível congelado durante o voo).
* **Pink Louie:** agachamento preparatório seguido de salto direcional de 2 células.
* **Yellow Louie:** chuta blocos destrutíveis pelo corredor e revela a saída caso o bloco estivesse sobre ela.
* **Purple Louie:** enfileira todas as bombas disponíveis na direção para onde o jogador olha.
* **Metal Louie:** ativa escudo de invencibilidade prolongado (5,2 segundos).

---

## Como Executar Localmente (macOS / Linux / Windows)

1. **Acesse a pasta raiz do projeto:**
   ```bash
   cd kurobons-revenge