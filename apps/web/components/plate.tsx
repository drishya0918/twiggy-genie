import Image from "next/image";
import { dishPhoto } from "@/lib/dishes";

/** A dish on a round plate. Decorative: the name is always written next to it. */
export function Plate({
  name,
  size,
  className = "",
}: {
  name: string;
  size: number;
  className?: string;
}) {
  return (
    <Image
      src={dishPhoto(name)}
      alt=""
      width={size}
      height={size}
      className={`plate ${className}`}
      style={{ width: size, height: size }}
    />
  );
}
