// Small original illustrations. No external images or font requests.
export function Genie() {
  return (
    <div className="mascot" aria-hidden="true">
      <svg viewBox="0 0 220 126" fill="none">
        <ellipse fill="#f3e1c7" cx="111" cy="112" rx="51" ry="5" />
        <path
          fill="#ffc846"
          stroke="#693b10"
          strokeWidth="1.8"
          d="M39 23Q40 40 54 40Q40 42 39 56Q37 42 25 40Q37 40 39 23ZM182 54Q183 65 193 66Q183 67 182 79Q180 67 171 66Q181 64 182 54Z"
        />
        <path
          fill="#ff955f"
          d="M174 10Q174 21 184 21Q174 22 174 32Q172 22 164 21Q173 20 174 10ZM21 75Q21 82 29 83Q22 83 21 92Q20 84 13 83Q21 82 21 75Z"
        />
        <path
          stroke="#c05628"
          strokeWidth="3"
          strokeLinecap="round"
          d="M48 78l-14-6m20 17-10 1m121-45 9-7m-11 49 11 4"
        />
      </svg>
      <img src="/genie.svg" alt="" />
    </div>
  )
}
export function Dish({ id }: { id: number }) {
  return (
    <svg
      className="dish"
      viewBox="0 0 120 94"
      fill="none"
      stroke="#71371e"
      strokeWidth="2.5"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <ellipse cx="61" cy="81" rx="43" ry="6" fill="#6b4322" opacity=".12" stroke="none" />
      {id === 0 ? (
        <g transform="rotate(-10 60 50)">
          <ellipse cx="60" cy="57" rx="54" ry="23" fill="#e4a753" />
          <ellipse cx="60" cy="52" rx="54" ry="23" fill="#fffae7" />
          <path fill="#55964f" d="M14 53Q34 22 107 48Q79 77 14 53Z" />
          <path d="M22 52L96 49" stroke="#bad065" />
          <path fill="#e89131" d="M13 42Q19 20 28 22L98 36Q111 49 96 59L25 46Z" />
          <path fill="#ffc65c" d="M13 42Q15 23 28 22L98 36Q85 36 84 51Z" />
          <path fill="#ffdd86" d="M85 49Q90 28 101 38Q108 48 96 59L85 57Z" />
          <path d="M91 53Q96 39 99 45L98 52" stroke="#a9501f" strokeWidth="4" />
          <path d="M33 30l6 1m5 9 11 1m9-4 9 2M23 36h4" stroke="#cc6919" />
          <path d="M33 56Q37 77 59 66L62 55M64 61Q72 78 88 68L92 58" fill="#ffc191" />
          <ellipse cx="47" cy="55" rx="15" ry="7" fill="#fcf6ce" />
          <ellipse cx="78" cy="58" rx="14" ry="7" fill="#f6732e" />
          <path d="M43 54h4m2 4h2m23 0 6-2" stroke="#507334" />
        </g>
      ) : id === 1 ? (
        <g>
          <path d="M20 44Q24 68 43 74L43 79H76V73Q100 63 100 44Z" fill="#ef773c" />
          <ellipse cx="60" cy="43" rx="41" ry="14" fill="#fff8d0" />
          <path
            d="M25 44Q24 33 35 31Q36 23 46 25Q51 16 61 22Q73 17 79 29Q91 26 95 44Q57 59 25 44"
            fill="#ffd06b"
          />
          <path
            d="M36 40l6-3m8 8 6 1m21-9 5 2M53 29l-5 3m13 4 5-3m3 11h5M35 57q24 11 51 0"
            stroke="#fff6d8"
            strokeWidth="4"
          />
          <circle cx="44" cy="42" r="3" fill="#68a14a" />
          <circle cx="73" cy="31" r="3" fill="#68a14a" />
          <path d="M54 26Q41 26 42 11Q57 13 58 21Q63 7 75 9Q75 22 57 26Z" fill="#70a854" />
          <path d="M75 47Q97 43 94 16Q108 47 75 47Z" fill="#e74c29" />
          <path d="M94 16l-3-6M44 73h32" />
        </g>
      ) : (
        <g>
          <path d="M95 6L64 51M106 11L74 51" strokeWidth="4" />
          <path
            d="M38 37Q41 23 49 26L65 20Q72 20 70 26V51M49 37Q57 28 61 30V48"
            stroke="#79351b"
            strokeWidth="8"
          />
          <path
            d="M38 37Q41 23 49 26L65 20Q72 20 70 26V51M49 37Q57 28 61 30V48"
            stroke="#ffbf48"
            strokeWidth="4"
          />
          <path d="M31 79L20 36L74 41L99 34L90 73L66 84Z" fill="#fff5d8" />
          <path d="M20 36L13 23L65 28L74 41Z" fill="#ff8a4a" />
          <path d="M74 41L99 34L90 73L66 84Z" fill="#ffa864" />
          <path d="M71 53L95 45M69 63L93 55M29 72l38 6" stroke="#e75c2f" />
          <path d="M46 46Q48 55 57 57Q47 58 46 68Q43 59 35 57Q45 55 46 46Z" fill="#ff7946" />
        </g>
      )}
    </svg>
  )
}
export function Bag() {
  return (
    <svg
      className="bag"
      viewBox="0 0 140 100"
      fill="none"
      strokeWidth="2.4"
      stroke="#855337"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <ellipse cx="71" cy="87" rx="43" ry="5" fill="#f3e7da" stroke="none" />
      <path d="M49 36C48 6 72 6 69 36M66 36C66 5 88 7 87 37" />
      <path fill="#ffd39e" d="M40 32L84 37L99 30L106 79L90 87L34 82Z" />
      <path fill="#eaa761" d="M84 37L99 30L106 79L90 87Z" />
      <path d="M52 44Q52 68 74 46M90 86l5-11 10 4m-10-4-3-32" />
      <path d="M55 69q7-6 13 0" stroke="#b4784b" />
      <path d="M21 47l-8-2m10 10-4 2m94-23 5-7m0 14 9-2" stroke="#ee915e" />
    </svg>
  )
}
