export const CARD_WIDTH = 8;

export function cardSize(aspect: number, maxHeight: number, contain: boolean) {
  const height = Math.min(CARD_WIDTH / aspect, maxHeight);
  // On short screens fit the card to the screenshot instead of trimming its edges.
  return { width: contain ? height * aspect : CARD_WIDTH, height };
}

export function phoneStrip(images: HTMLImageElement[]) {
  // Match the 16:10 desktop thumbnails so the card stays still between slides.
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = 640;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#232326';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  const totalAspect = images.reduce((sum, image) => sum + image.width / image.height, 0);
  const height = Math.min(canvas.height, canvas.width / totalAspect);
  const gap = (canvas.width - height * totalAspect) / (images.length + 1);
  let x = gap;
  for (const image of images) {
    const width = height * image.width / image.height;
    ctx.drawImage(image, x, (canvas.height - height) / 2, width, height);
    x += width + gap;
  }
  return canvas;
}
