export function Brand() {
  return <span className="brand"><img src="/mark.svg" alt="" width="35" height="35" />LearnCard</span>;
}

export function Landscape() {
  return <svg className="landscape" aria-hidden viewBox="0 0 520 290" fill="none">
    <defs>
      <pattern id="dots" width="7" height="7" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".85" fill="#164c41" opacity=".24" />
      </pattern>
    </defs>
    <circle cx="357" cy="103" r="72" fill="#f7c777" />
    <path d="M10 218Q95 116 188 159T342 148Q444 104 511 204L490 232H42Z" fill="#b9dfcc" />
    <path d="M47 230Q169 94 293 179T505 174L492 235Z" fill="#77b9a0"/>
    <path d="M49 220Q155 113 285 180L271 227Z" fill="url(#dots)"/>
    <path d="M54 219Q188 198 295 181T501 200L476 235H55Z" fill="#38846f"/>
    <ellipse cx="261" cy="234" rx="231" ry="22" fill="#256653" />
    <ellipse cx="250" cy="238" rx="136" ry="11" fill="#154e43"/>
    <g stroke="#184e42" strokeWidth="2.8" strokeLinejoin="round">
      <g transform="rotate(-14 217 149)">
        <rect x="123" y="55" width="144" height="168" rx="14" fill="#f4ad54"/>
        <rect x="129" y="50" width="144" height="168" rx="14" fill="#ffda92"/>
      </g>
      <g transform="rotate(9 277 151)">
        <rect x="194" y="55" width="158" height="176" rx="15" fill="#508f77"/>
        <rect x="187" y="49" width="158" height="176" rx="15" fill="#fffdf5"/>
        <path d="M296 50V90L308 80L320 90V50Z" fill="#f4ad54"/>
        <path d="M260 148Q260 119 273 95" strokeLinecap="round"/>
        <path d="M263 130Q229 129 223 94Q263 93 263 130Z" fill="#94d0aa"/>
        <path d="M265 117Q262 89 295 81Q296 110 265 117Z" fill="#38846f"/>
        <path d="M218 168H314M233 185H299" strokeWidth="7" strokeLinecap="round" stroke="#c3dcd0"/>
      </g>
      <path d="M117 232Q65 196 82 166Q105 165 111 203Q109 165 131 168Q147 175 117 232Z" fill="#509e80"/>
      <path d="M382 230Q345 188 359 178Q371 167 388 201Q384 151 410 145Q435 162 401 207Q429 183 439 197Q442 214 395 233Z" fill="#9ad2a3"/>
      <path d="M389 231L405 170M116 229L94 186M74 81Q86 79 91 87Q95 77 108 76M419 54Q431 53 436 59Q441 48 454 49" strokeLinecap="round"/>
      <path d="M162 19Q162 39 178 39Q162 39 162 58Q162 39 146 39Q162 39 162 19ZM448 108Q448 124 461 124Q448 124 448 140Q448 124 435 124Q448 124 448 108Z" fill="#ffda92" strokeWidth="2"/>
    </g>
  </svg>;
}
