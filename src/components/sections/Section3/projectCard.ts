export const CARD_WIDTH = 8;

export function cardSize(aspect: number, maxHeight: number, contain: boolean) {
  const height = Math.min(CARD_WIDTH / aspect, maxHeight);
  // On short screens fit the card to the screenshot instead of trimming its edges.
  return { width: contain ? height * aspect : CARD_WIDTH, height };
}

export function phoneStrip(images: HTMLImageElement[]) {
  // All views in a strip share a phone viewport. Use whole pixels at each join.
  const width = Math.floor(1024 / images.length);
  const canvas = document.createElement('canvas');
  canvas.width = width * images.length;
  canvas.height = Math.round(width * images[0].height / images[0].width);
  const ctx = canvas.getContext('2d')!;
  images.forEach((image, index) => {
    ctx.drawImage(image, index * width, 0, width, canvas.height);
  });
  return canvas;
}
