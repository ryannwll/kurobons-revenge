import sys
import pygame
from src.settings import WIDTH, HEIGHT, FPS, TITLE, BACKGROUND_COLOR, TILE_SIZE
from src.level import Level
from src.player import Player
from src.bomb import Bomb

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
    bombs = []

    # Loop principal do jogo e os eventos
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    player.reset()
                    bombs.clear()
                    level.reset()
                elif event.key == pygame.K_z:
                    if len(bombs) < player.max_bombs:
                        col = player.rect.centerx // TILE_SIZE
                        row = player.rect.centery // TILE_SIZE
                    if not any(b.col == col and b.row == row for b in bombs):
                        bombs.append(Bomb(col, row, player.fire_range))
    #
        player.handle_input(level.grid, bombs)
        for bomb in bombs:
            bomb.update(level.grid, bombs)
            player.update_bomb_solidity(bombs)

        player.check_explosion_collision(bombs)

        if not player.alive:
            print("Player took damage")
            player.reset()
            level.reset()
            bombs.clear()

        exit_rect = level.get_exit_rect()
        if exit_rect and exit_rect.collidepoint(player.rect.center):
            print(f"Level {level.stage_id} Clear! Congratulations!")
            level.next_stage()
            player.x = float(player.start_x)
            player.y = float(player.start_y)
            player.rect_x = player.start_x
            player.rect_y = player.start_y
            bombs.clear()
        

            
    # Desenho: limpa a tela com a cor de fundo frame a frame
        screen.fill(BACKGROUND_COLOR)
        level.draw(screen)
        for bomb in bombs:
            bomb.draw(screen)
        player.draw(screen)

        bombs = [b for b in bombs if not b.finished]

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()

