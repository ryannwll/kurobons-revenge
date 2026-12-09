import pygame
from src.settings import WIDHT, HEIGHT, FPS, TITLE, BACKGROUND_COLOR

# Iniciando a instancia e configuracoes iniciais como tela e titulo
pygame.init()
screen = pygame.display.set_mode((WIDHT, HEIGHT))
pygame.display.set_caption(TITLE)

# Controle do loop que mantem a tela ativa e limita o FPS
clock = pygame.time.Clock()
running = True

# Loop principal do jogo e os eventos
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

            
# Desenho: limpa a tela com a cor de fundo frame a frame
    screen.fill(BACKGROUND_COLOR)
    pygame.display.flip()
    clock.tick(FPS)

pygame.quit()