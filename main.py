import sys
import pygame
from src.settings import WIDTH, HEIGHT, FPS, TITLE, BACKGROUND_COLOR
from src.level import Level
from src.player import Player

# Iniciando a instancia e configuracoes iniciais como tela e titulo
def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(TITLE)

   
    # Controle do loop que mantem a tela ativa e limita o FPS
    clock = pygame.time.Clock()
    level = Level()
    player = Player(1, 1)
    running = True

    # Loop principal do jogo e os eventos
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    player.reset()
    #
        player.handle_input(level.grid)

            
    # Desenho: limpa a tela com a cor de fundo frame a frame
        screen.fill(BACKGROUND_COLOR)
        level.draw(screen)
        player.draw(screen)

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()

