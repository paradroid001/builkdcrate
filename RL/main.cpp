#include <algorithm>
#include <array>
#include <cctype>
#include <curses.h>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr int kWidth = 25;
constexpr int kHeight = 13;
constexpr int kRelicsToWin = 4;

const std::array<std::string, kHeight> kLayout{
    "#########################",
    "#.......#...............#",
    "#.###...#...#####.###...#",
    "#...#.......#.....#.....#",
    "###.#.#####.#.#####.###.#",
    "#...#.....#.#...........#",
    "#.#######.#.#####.#####.#",
    "#.........#.....#.#.....#",
    "#.#####.#####.#.#.#.###.#",
    "#.....#.......#...#.....#",
    "#.#########.#####.###...#",
    "#.......................#",
    "#########################",
};

struct Point {
    int x;
    int y;
};

bool operator==(const Point& lhs, const Point& rhs) {
    return lhs.x == rhs.x && lhs.y == rhs.y;
}

bool operator!=(const Point& lhs, const Point& rhs) {
    return !(lhs == rhs);
}

enum class Tile { floor, potion, relic };

struct Enemy {
    Point position;
    int hp;
};

class Terminal {
public:
    Terminal() : ready_(initscr() != nullptr) {
        if (!ready_) {
            return;
        }
        cbreak();
        noecho();
        keypad(stdscr, TRUE);
        curs_set(0);
    }

    Terminal(const Terminal&) = delete;
    Terminal& operator=(const Terminal&) = delete;

    ~Terminal() {
        if (ready_) {
            endwin();
        }
    }

    bool ready() const {
        return ready_;
    }

private:
    bool ready_;
};

class Game {
public:
    explicit Game(std::uint64_t seed) : rng_(seed) {
        placeObjects();
    }

    int run() {
        Terminal terminal;
        if (!terminal.ready()) {
            std::cerr << "Unable to initialize the terminal.\n";
            return EXIT_FAILURE;
        }

        message_ = "Recover four relics (*) and reach the gate (>).";
        render();

        while (!over_) {
            const int key = getch();
            if (key == ERR || key == KEY_RESIZE) {
                render();
                continue;
            }
            if (key == 'q' || key == 'Q') {
                return EXIT_SUCCESS;
            }
            if (key == '?' || key == 'h' || key == 'H') {
                message_ =
                    "WASD or arrows: move/attack | ! potion | g goblin | Q quit";
                render();
                continue;
            }

            const char command = commandFor(key);
            if (!handleMove(command)) {
                message_ = "Unknown command. Press ? for help.";
                render();
                continue;
            }

            moveEnemies();
            ++turn_;
            render();
        }

        render();
        mvprintw(kHeight + 5, 0, "Press any key to exit.");
        refresh();
        getch();
        return won_ ? EXIT_SUCCESS : EXIT_FAILURE;
    }

private:
    bool passable(const Point& point) const {
        return point.x >= 0 && point.x < kWidth &&
               point.y >= 0 && point.y < kHeight &&
               kLayout[point.y][point.x] != '#';
    }

    Point randomFloor() {
        std::uniform_int_distribution<int> xRange(1, kWidth - 2);
        std::uniform_int_distribution<int> yRange(1, kHeight - 2);
        Point point{};
        do {
            point = {xRange(rng_), yRange(rng_)};
        } while (!passable(point) || point == player_ ||
                 std::any_of(enemies_.begin(), enemies_.end(),
                             [&](const Enemy& enemy) {
                                 return enemy.position == point;
                             }) ||
                 tiles_[point.y][point.x] != Tile::floor);
        return point;
    }

    void placeObjects() {
        player_ = {1, 1};
        for (auto& row : tiles_) {
            row.fill(Tile::floor);
        }

        for (int i = 0; i < kRelicsToWin; ++i) {
            const Point position = randomFloor();
            tiles_[position.y][position.x] = Tile::relic;
        }
        for (int i = 0; i < 3; ++i) {
            const Point position = randomFloor();
            tiles_[position.y][position.x] = Tile::potion;
        }
        for (int i = 0; i < 6; ++i) {
            enemies_.push_back({randomFloor(), 2});
        }
        exit_ = randomFloor();
    }

    static bool isMove(char command) {
        return command == 'w' || command == 'a' ||
               command == 's' || command == 'd';
    }

    Point offsetFor(char command) const {
        switch (command) {
            case 'w': return {0, -1};
            case 'a': return {-1, 0};
            case 's': return {0, 1};
            case 'd': return {1, 0};
            default: return {0, 0};
        }
    }

    static char commandFor(int key) {
        switch (key) {
            case KEY_UP: return 'w';
            case KEY_LEFT: return 'a';
            case KEY_DOWN: return 's';
            case KEY_RIGHT: return 'd';
            default:
                return static_cast<char>(std::tolower(
                    static_cast<unsigned char>(key)));
        }
    }

    bool handleMove(char command) {
        if (!isMove(command)) {
            return false;
        }

        const Point delta = offsetFor(command);
        const Point target{player_.x + delta.x, player_.y + delta.y};
        if (!passable(target)) {
            message_ = "A wall blocks your path.";
            return true;
        }

        auto enemy = std::find_if(
            enemies_.begin(), enemies_.end(),
            [&](const Enemy& value) { return value.position == target; });
        if (enemy != enemies_.end()) {
            --enemy->hp;
            message_ = "You strike the goblin!";
            if (enemy->hp == 0) {
                message_ = "The goblin falls. (+10 score)";
                enemies_.erase(enemy);
                score_ += 10;
                player_ = target;
                inspectFloor();
            }
            return true;
        }

        player_ = target;
        inspectFloor();
        return true;
    }

    void inspectFloor() {
        if (tiles_[player_.y][player_.x] == Tile::relic) {
            tiles_[player_.y][player_.x] = Tile::floor;
            ++relics_;
            score_ += 25;
            message_ = "You recover an ember relic! (" +
                       std::to_string(relics_) + "/" +
                       std::to_string(kRelicsToWin) + ")";
        } else if (tiles_[player_.y][player_.x] == Tile::potion) {
            tiles_[player_.y][player_.x] = Tile::floor;
            const int restored = std::min(3, maxHp_ - hp_);
            hp_ += restored;
            message_ = "You drink a healing draught (+" +
                       std::to_string(restored) + " HP).";
        }

        if (player_ == exit_) {
            if (relics_ == kRelicsToWin) {
                won_ = true;
                over_ = true;
                message_ = "You escaped! Final score: " +
                           std::to_string(score_ + hp_ * 2);
            } else {
                message_ = "The gate is dark. Recover all four relics.";
            }
        }
    }

    bool occupiedByEnemy(const Point& point) const {
        return std::any_of(enemies_.begin(), enemies_.end(),
                           [&](const Enemy& enemy) {
                               return enemy.position == point;
                           });
    }

    void moveEnemies() {
        if (over_) {
            return;
        }

        for (Enemy& enemy : enemies_) {
            const int dx = player_.x - enemy.position.x;
            const int dy = player_.y - enemy.position.y;
            if (std::abs(dx) + std::abs(dy) == 1) {
                --hp_;
                message_ = "A goblin slashes you! (-1 HP)";
                if (hp_ <= 0) {
                    hp_ = 0;
                    over_ = true;
                    message_ = "The dungeon claims another adventurer.";
                    return;
                }
                continue;
            }

            std::vector<Point> choices;
            if (dx != 0) {
                choices.push_back({enemy.position.x + (dx > 0 ? 1 : -1),
                                   enemy.position.y});
            }
            if (dy != 0) {
                choices.push_back({enemy.position.x,
                                   enemy.position.y + (dy > 0 ? 1 : -1)});
            }

            std::shuffle(choices.begin(), choices.end(), rng_);
            for (const Point& choice : choices) {
                if (passable(choice) && choice != player_ &&
                    !occupiedByEnemy(choice)) {
                    enemy.position = choice;
                    break;
                }
            }
        }
    }

    char tileChar(const Point& point) const {
        for (const Enemy& enemy : enemies_) {
            if (enemy.position == point) {
                return 'g';
            }
        }
        if (point == player_) {
            return '@';
        }
        if (point == exit_) {
            return '>';
        }
        if (tiles_[point.y][point.x] == Tile::relic) {
            return '*';
        }
        if (tiles_[point.y][point.x] == Tile::potion) {
            return '!';
        }
        return kLayout[point.y][point.x];
    }

    void render() const {
        erase();
        if (LINES < kHeight + 7 || COLS < kWidth) {
            mvaddstr(0, 0, "Terminal too small. Resize to at least 25x20.");
            refresh();
            return;
        }

        mvprintw(0, 0, "EMBER VAULT");
        for (int x = 0; x < kWidth; ++x) {
            mvaddch(1, x, '=');
        }
        for (int y = 0; y < kHeight; ++y) {
            for (int x = 0; x < kWidth; ++x) {
                mvaddch(y + 2, x, tileChar({x, y}));
            }
        }
        mvprintw(kHeight + 2, 0,
                 "HP %d/%d  Relics %d/%d  Score %d  Turn %d",
                 hp_, maxHp_, relics_, kRelicsToWin, score_, turn_);
        mvaddnstr(kHeight + 3, 0, message_.c_str(), COLS);
        mvaddnstr(kHeight + 4, 0,
                  "WASD/arrows: move   ?: help   Q: quit", COLS);
        refresh();
    }

    Point player_{};
    Point exit_{};
    std::array<std::array<Tile, kWidth>, kHeight> tiles_{};
    std::vector<Enemy> enemies_;
    std::mt19937_64 rng_;
    int hp_ = 12;
    const int maxHp_ = 12;
    int relics_ = 0;
    int score_ = 0;
    int turn_ = 0;
    std::string message_;
    bool over_ = false;
    bool won_ = false;
};

std::uint64_t parseSeed(int argc, char** argv) {
    if (argc < 2) {
        return std::random_device{}();
    }
    const std::string argument(argv[1]);
    if (argument == "--help") {
        std::cout << "Usage: ember_vault [--seed NUMBER]\n";
        std::exit(EXIT_SUCCESS);
    }
    if (argument != "--seed" || argc != 3) {
        std::cerr << "Usage: ember_vault [--seed NUMBER]\n";
        std::exit(EXIT_FAILURE);
    }

    try {
        std::size_t consumed = 0;
        const std::uint64_t seed = std::stoull(argv[2], &consumed);
        if (consumed != std::string(argv[2]).size()) {
            throw std::invalid_argument("trailing characters");
        }
        return seed;
    } catch (const std::exception&) {
        std::cerr << "Invalid seed. Expected an unsigned integer.\n";
        std::exit(EXIT_FAILURE);
    }
}

}  // namespace

int main(int argc, char** argv) {
    const std::uint64_t seed = parseSeed(argc, argv);
    return Game(seed).run();
}
