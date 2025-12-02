library(terra)
library(tidyterra)
library(tidyverse)
library(cowplot)
require(ggspatial)

target_dir <-　commandArgs(trailingOnly=TRUE)[1] # データの入っているディレクトリ 
#target_dir <- "data/2025_0709_千枚小屋/月光荘柵外"
#title <- "2025/7/10 月光荘柵外"
title <- commandArgs(trailingOnly=TRUE)[2] # 図のタイトル
x <- commandArgs(trailingOnly=TRUE)[3] %>% as.numeric() # コドラートの横幅 (m)

y <- commandArgs(trailingOnly=TRUE)[4] %>% as.numeric() # コドラートの縦幅 (m)
max_h <- commandArgs(trailingOnly=TRUE)[5] %>% as.numeric() # プロットする植生高の最大値 (cm)

fname <- str_c(target_dir, "/result.jpg")
e <- ext(500000, 500000+x, 0, y)

ortho_file <- list.files(target_dir, pattern = "orthophoto", full.names = T)
dsm_file <- list.files(target_dir, pattern = "dsm", full.names = T)

ortho <- rast(ortho_file) %>%
  select(c(red, green, blue)) %>%
  crop(e) %>%
  aggregate(2)

dsm <- rast(dsm_file) %>%
  crop(e)

no_plant <- terra::resample(dsm, ortho, method = "near") %>%
  c(ortho) %>%
  mutate(gr = green / (green + red)) %>%
  mutate(no_plant = (gr < 0.5) & (dsm < 0.20)) %>%
  mutate(no_plant = ifelse(is.na(no_plant), FALSE, no_plant)) %>%
  mutate(no_plant = ifelse(no_plant, "植生無", "植生有")) %>%
  mutate(no_plant = factor(no_plant, levels = c("植生有", "植生無"))) %>%
  select(no_plant)

no_plant_ratio <- no_plant %>%
  as_tibble() %>%
  mutate(no_plant = ifelse(no_plant=="植生無", 1, 0)) %>%
  pull(no_plant) %>%
  mean() %>%
  round(3)

p_noplant <- ggplot() +
  geom_spatraster(data = no_plant) +
  ggspatial::annotation_scale(
    pad_y = unit(0.5, "cm"),
    pad_x = unit(1, "cm"),
    text_cex = 1, line_width = 1.5) +
  theme_void() +
  theme(
    axis.text = element_blank(),
    legend.title = element_text(size = 16),
    legend.text = element_text(size = 12),
    plot.title = element_text(hjust = 0.5, size = 12),
  ) +
  scale_fill_manual(name = "", values = c("#2e8b57", "#deb887"))

p_ortho <- ggplot() +
  geom_spatraster_rgb(data = ortho) +
  theme_void() +
  ggtitle(
    title,
    subtitle = str_c(
      "無植生率 (GR<0.5 かつ <20cm で判定): ", no_plant_ratio * 100, " %")
  ) +
  theme(
    axis.text = element_blank(),
    plot.title = element_text(hjust = 0.5, size = 20),
    plot.subtitle = element_text(hjust = 0.5, size = 16)
  )

p_dsm <- ggplot() +
  geom_spatraster(data = dsm * 100) +
  ggspatial::annotation_scale(
    pad_y = unit(0.5, "cm"),
    pad_x = unit(1, "cm"),
    text_cex = 1, line_width = 1.5) +
  theme_void() +
  theme(
    axis.text = element_blank(),
    legend.title = element_text(size = 16),
    legend.text = element_text(size = 12)
  ) +
  scale_fill_viridis_c(name = "植生高(cm)", limits = c(-10, max_h))

p_plant_height <- dsm %>%
  tidyterra::as_tibble() %>%
  mutate(dsm = dsm * 100) %>%
  ggplot(aes(x = dsm)) +
  geom_histogram(binwidth = 10) +
  xlim(c(-10, max_h)) +
  coord_flip() +
  theme_void() +
  theme(
    axis.text.x = element_blank(),
    axis.text.y = element_text(size = 12),
    axis.title.x = element_text(size = 12),
    axis.title.y = element_text(size = 12, angle = 90),
    plot.margin = unit(c(1,1,1,2), "lines")
  ) +
  labs(x = "植生高(cm)", y = "頻度")

p1 <- plot_grid(
  p_ortho, p_dsm, p_noplant, nrow = 3, align = "v",
  hjust = -0.7, rel_heights = c(1.2,1,1), rel_widths = c(1,1,1)
)

p <- plot_grid(
  p1, p_plant_height, ncol = 2, align = "v",
  rel_widths = c(3,1)
)

ggsave(str_c(fname), 
       p, width = 10, height = 5.5,
       bg = "white")
