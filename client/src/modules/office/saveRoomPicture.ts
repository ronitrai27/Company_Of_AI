import type { RootState } from "@react-three/fiber";
import { backgroundUrl } from "./backgrounds";
import type { RoomId } from "./view";

/** Read one frame from the live scene and add the same centered cover image as the office view. */
export async function saveRoomPicture(
  { gl, scene, camera }: Pick<RootState, "gl" | "scene" | "camera">,
  background: number,
  room: RoomId,
) {
  const source = gl.domElement;
  const { width, height } = source;
  const picture = document.createElement("canvas");
  picture.width = width;
  picture.height = height;
  const context = picture.getContext("2d");
  if (!context || !width || !height || gl.getContext().isContextLost()) {
    throw new Error("The room canvas is unavailable.");
  }

  // The WebGL drawing buffer is transient. Copy it before yielding to the browser.
  gl.render(scene, camera);
  context.drawImage(source, 0, 0);

  context.globalCompositeOperation = "destination-over";
  const url = backgroundUrl(background);
  if (url) {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.max(
      width / image.naturalWidth,
      height / image.naturalHeight,
    );
    const w = image.naturalWidth * scale;
    const h = image.naturalHeight * scale;
    context.drawImage(image, (width - w) / 2, (height - h) / 2, w, h);
  }
  context.fillStyle = "white";
  context.fillRect(0, 0, width, height);

  const png = await new Promise<Blob | null>((resolve) =>
    picture.toBlob(resolve, "image/png"),
  );
  if (!png) throw new Error("The room picture could not be encoded.");

  const download = document.createElement("a");
  download.href = URL.createObjectURL(png);
  download.download = room === "meeting" ? "meeting-room.png" : "office.png";
  download.click();
  // Let the browser start reading the URL before releasing the blob.
  window.setTimeout(() => URL.revokeObjectURL(download.href), 1000);
}
