import * as React from "react";

interface AiLoaderProps {
  size?: number;
  text?: string;
}

export const AiLoader: React.FC<AiLoaderProps> = ({ size = 120, text = "Processing" }) => {
  const letters = text.split("");

  return (
    <div className="flex items-center justify-center">
      <div
        className="relative flex items-center justify-center select-none"
        style={{ width: size, height: size }}
      >
        {letters.map((letter, index) => (
          <span
            key={index}
            className="inline-block text-[#4fc3f7] text-sm font-light tracking-wider"
            style={{
              opacity: 0.4,
              animation: `loaderLetter 3s infinite`,
              animationDelay: `${index * 0.1}s`,
            }}
          >
            {letter}
          </span>
        ))}
        <div
          className="absolute inset-0 rounded-full"
          style={{
            animation: `loaderCircle 5s linear infinite`,
          }}
        />
      </div>
    </div>
  );
};
