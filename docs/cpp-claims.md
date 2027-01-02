# 補章（C++ の読み方）の説明と根拠

`chapters/cpp-notes.html` の C++ の文法の説明を、何で確かめたかの正本。補章の説明を足す・直すときに、同じ行を直す。補章の末尾・`index.html`・`README.md` の「確かめた範囲」の文は、この表から作る。PX4 のコードの中身の説明は、章末の出典のソースで確かめているので、ここには書かない。

確かめ方:
- **原文**: ページの原文か、その引用を読んだ
- **要約だけ**: 原文が途中までしか取れず、残りは要約で確かめた
- **弱い**: 関係する記述はあるが、説明そのものの明文は無い
- **未確認**: 資料と照らしていない

「未確認」「要約だけ」「弱い」の行は、注記に名前を挙げるか、「など」に含めた理由を、右の欄に書く。ページの名前は cppreference.com のもので、URL は補章の CPP.12 にある。

| 節 | 説明 | 根拠 | 確かめ方 | 注記での扱い |
|---|---|---|---|---|
| CPP.1 | データと関数を1つの型にまとめる、インスタンス、`.` で関数を呼ぶ | 無し | 未確認 | 「クラスの基本の書き方」 |
| CPP.1 | `public`・`private`・`protected` の範囲 | Derived classes に private の記述だけ | 未確認 | 名前を挙げる |
| CPP.1 | 特別に許した相手（`friend`） | Derived classes に一言だけ | 未確認 | 名前を挙げる |
| CPP.1 | クラスの外に関数の中身を書く（`Limiter::apply`） | 無し | 未確認 | 「クラスの基本の書き方」 |
| CPP.1 | `this` は自分のインスタンスを指す | The this pointer | 原文 | |
| CPP.1 | `struct` と `class` の既定の違い、型の名前に `struct` を付けない | Derived classes に継承の指定の既定だけ | 未確認 | 名前を挙げる |
| CPP.2 | 名前の付け方 | Google C++ Style Guide、PX4 の code.md | 原文 | |
| CPP.3.1 | クラスと同じ名前で、戻り値の型が無い関数がコンストラクタ | 無し（ページは読んだが、この点の記録が無い） | 未確認 | 「クラスの基本の書き方」 |
| CPP.3.1 | 初期化は、基底クラス、メンバー変数（宣言した順）、`{ }` の中の順 | Constructors and member initializer lists | 原文 | |
| CPP.3.2 | 空の `{ }` で、数値は 0、`bool` は false | Value-initialization、Zero-initialization | 原文 | |
| CPP.3.2 | 空の `{ }` で、構造体の全部の項目が 0。宣言に初めの値があればその値 | Aggregate initialization。uORB の構造体にコンストラクタも初めの値も無いことは `Tools/msg/templates/uorb/msg.h.em` | 原文 | |
| CPP.3.2 | 初期化リストと宣言の初めの値の両方があれば、初期化リストを使う | Constructors and member initializer lists | 原文 | |
| CPP.3.2 | `( )` で値を渡す宣言、名前の無いインスタンス | 無し | 未確認 | 名前を挙げる |
| CPP.3.2 | 関数の中の `float x;` や `vehicle_status_s status;` は、中身が決まっていない | Default-initialization（構造体の例は無く、規則からの推論） | 原文 | |
| CPP.3.3 | デストラクタは消えるときに自動で呼ばれる。関数の中の変数は `{ }` を抜けるときに消える | Destructors | 原文 | |
| CPP.3.3 | `new` は確保のあとコンストラクタ、`delete` はデストラクタのあと解放 | new expression、delete expression | 原文 | |
| CPP.3.3 | `= default`、`= delete` | Function declaration | 要約だけ | 名前を挙げる |
| CPP.4 | 継承、`public` の継承で使えるもの、`private` は派生クラスから使えない | Derived classes | 原文 | |
| CPP.4 | `virtual`、`override`、仮想デストラクタ、派生クラスの関数が動く | virtual function specifier | 原文 | |
| CPP.4 | 派生クラスのポインタは、そのまま基底クラスのポインタとして使える | 無し（virtual のページの例が、その形を前提にしている） | 未確認 | 「など」（上の行の説明の前提） |
| CPP.4 | デストラクタは名前が違っても上書きになる | 無し | 未確認 | 「など」（`override` の補足で、読み方には響かない） |
| CPP.4 | `= 0` のクラスはインスタンスを作れない。中身は基底クラスにも書ける | Abstract class | 原文 | |
| CPP.4 | `final` | 無し | 未確認 | 名前を挙げる |
| CPP.4 | 基底クラスの関数を、名前を付けて呼ぶ | 無し | 未確認 | 名前を挙げる |
| CPP.5 | 複数のクラスを並べて継承する。規約が避けるように書いている | Derived classes、Google C++ Style Guide | 原文 | |
| CPP.6 | 参照は別名で、宣言のときに決め、指し直せない | Reference declaration、Reference initialization | 原文 | |
| CPP.6 | `const` の引数、`const` の関数 | Google の規約に引数の使い分けだけ | 未確認 | 名前を挙げる |
| CPP.6 | `&` の見分け方（参照、アドレス、ビットごとの AND） | 無し | 未確認 | 「など」（あとの2つは C 言語と同じ） |
| CPP.7.1 | `::`、名前空間、`using namespace` の効く範囲 | Namespaces | 原文 | |
| CPP.7.2 | クラスの中の `static` は1つだけで、`this` が無い | static members | 原文 | |
| CPP.7.3 | `enum class` は整数へ自動で変わらない | Enumeration declaration | 原文 | |
| CPP.7.3 | `: uint8_t` は値を入れる整数の型 | 無し（ページは読んだが、この点の記録が無い） | 未確認 | 「など」（1か所だけの補足） |
| CPP.7.4 | `nullptr` は何も指さないことを表す値 | nullptr | 原文 | |
| CPP.8 | テンプレートはひな形で、型や値を渡して型を作る | Class template（値の例は無い） | 原文 | |
| CPP.8 | 違う型を渡すとコンパイルエラー。自分の型を基底クラスのひな形に渡す形 | 無し | 未確認 | 「など」（PX4 の `Publication.hpp` と `i2c_spi_buses.h` の読み方で、文法の一般の説明ではない） |
| CPP.8 | `std::array<float, 3>` は3つの配列 | 無し | 未確認 | 名前を挙げる |
| CPP.9 | 演算子の動きを、メンバー関数かクラスの外の関数で決める | Operator overloading | 原文 | |
| CPP.9 | `v(2) = 0.f` は、参照を返すので代入できる | PX4 の `Vector.hpp` の `operator()` | 原文 | |
| CPP.10 | 引数の既定の値 | Default arguments | 原文 | |
| CPP.10 | オーバーロード | Overload resolution（冒頭の文） | 原文 | |
| CPP.10 | `static_cast<float>(x)` が `(float)x` に当たる | static_cast conversion | 弱い | 名前を挙げる |
| CPP.10 | `auto` | Placeholder type specifiers | 原文 | |
| CPP.10 | ラムダ式の `[this]`・`[=]`・`->` | Lambda expressions | 原文 | |
| CPP.10 | `*this` は自分のインスタンスそのもの | The this pointer | 原文 | |
| CPP.10 | `100ms` | operator""ms | 原文 | |
| CPP.10 | `std::make_shared` が作るもの | std::make_shared | 原文 | |
| CPP.10 | `std::make_shared` で作ったものが消える時期 | std::make_shared の注記に一言だけ | 弱い | 名前を挙げる |
| CPP.10 | `explicit` | explicit specifier | 原文 | |
| CPP.10 | `std::cout`、`<<` をつなぐこと、`std::endl` | std::cout、operator<<、Input/output manipulators | 原文 | |

CPP.11 は、CPP.1〜10 の説明を1行ずつ当てはめる節なので、行を立てない。
