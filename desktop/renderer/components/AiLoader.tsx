import * as React from "react";

interface LoaderProps {
  size?: number;
  text?: string;
}

export const AiLoader: React.FC<LoaderProps> = ({ size = 180, text = "Generating" }) => {
  const letters = text.split("");

  return (
    <div className="flex items-center justify-center">
      <div
        className="relative flex items-center justify-center font-inter select-none"
        style={{ width: size, height: size }}
      >
        {letters.map((letter, index) => (
          <span
            key={index}
            className="inline-block text-[#4fc3f7] opacity-40 text-sm font-mono tracking-widest"
            style={{
              animation: `loaderLetter 3s infinite`,
              animationDelay: `${index * 0.1}s`,
            }}
          >
            {letter}
          </span>
        ))}
        <div
          className="absolute inset-0 rounded-full"
          style={{ animation: `loaderCircle 5s linear infinite` }}
        />
      </div>
    </div>
  );
};
