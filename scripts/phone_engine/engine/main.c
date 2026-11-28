// The engine on a computer: a bridge between the engine and stdin/stdout, one JSON
// message per line. `carterkit run --phone` and the tests start it. The app does not
// contain this file: it calls carter_engine.h directly.
//
//   carter-engine [--heap 16M] [--steps N] [--files DIR[=PREFIX]]... [--dev] [--plain]
//                 VOCABULARY|- SCRIPT OPTIONS
//
//   --files   Python files the script may import: a folder (as PREFIX/...) or one file
//   --dev     look in --files before the built-in modules (run carterkit from its sources)
//   --plain   print what the script prints as it is (errors go to stderr)
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "carter_engine.h"

static int plain;
static carter_file files[4096];
static size_t n_files;

static char *slurp(const char *path, size_t *len) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        perror(path);
        exit(2);
    }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    rewind(f);
    char *s = malloc((size_t)n + 1);
    if (!s || fread(s, 1, (size_t)n, f) != (size_t)n) {
        fprintf(stderr, "%s: cannot read\n", path);
        exit(2);
    }
    s[n] = 0;
    fclose(f);
    *len = (size_t)n;
    return s;
}

static void add_file(const char *full, const char *as) {
    if (n_files < 4096) {
        files[n_files].path = strdup(as);
        files[n_files].data = slurp(full, &files[n_files].len);
        n_files++;
    }
}

static void add_files(const char *dir, const char *prefix) {
    DIR *d = opendir(dir);
    if (!d) {
        const char *name = strrchr(dir, '/');         // one file
        add_file(dir, prefix[0] ? prefix : name ? name + 1 : dir);
        return;
    }
    struct dirent *entry;
    while ((entry = readdir(d)) != NULL) {
        const char *name = entry->d_name;
        if (name[0] == '.' || strcmp(name, "__pycache__") == 0) {
            continue;
        }
        char full[4096], as[4096];
        snprintf(full, sizeof full, "%s/%s", dir, name);
        snprintf(as, sizeof as, "%s%s%s", prefix, prefix[0] ? "/" : "", name);
        struct stat st;
        if (stat(full, &st) != 0) {
            continue;
        }
        if (S_ISDIR(st.st_mode)) {
            add_files(full, as);
        } else if (strlen(name) > 3 && strcmp(name + strlen(name) - 3, ".py") == 0) {
            add_file(full, as);
        }
    }
    closedir(d);
}

static void write_json_text(const char *bytes, size_t len) {
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)bytes[i];
        if (c == '"' || c == '\\') {
            putchar('\\');
            putchar(c);
        } else if (c == '\n') {
            fputs("\\n", stdout);
        } else if (c < 0x20) {
            printf("\\u%04x", c);
        } else {
            putchar(c);
        }
    }
}

static void out(void *user, int kind, const char *bytes, size_t len) {
    (void)user;
    if (kind == CARTER_OUT_MESSAGE) {
        if (plain) {
            fwrite(bytes, 1, len, stderr);
            fputc('\n', stderr);
            return;
        }
        fwrite(bytes, 1, len, stdout);
        putchar('\n');
    } else if (kind == CARTER_OUT_PRINT) {
        if (plain) {
            fwrite(bytes, 1, len, stdout);
        } else {
            fputs("{\"t\":\"print\",\"text\":\"", stdout);
            write_json_text(bytes, len);
            fputs("\"}", stdout);
        }
        putchar('\n');
    } else {
        if (bytes[0]) {
            if (plain) {
                fprintf(stderr, "%s\n", bytes);
            } else {
                fputs("{\"t\":\"error\",\"where\":\"engine\",\"text\":\"", stdout);
                write_json_text(bytes, strlen(bytes));
                fputs("\"}\n", stdout);
            }
        }
        fflush(stdout);
        fflush(stderr);
        _exit((int)len);
    }
    fflush(stdout);
}

static size_t size_arg(const char *text) {
    char *end;
    double n = strtod(text, &end);
    if (*end == 'M' || *end == 'm') {
        n *= 1024 * 1024;
    } else if (*end == 'K' || *end == 'k') {
        n *= 1024;
    }
    return (size_t)n;
}

int main(int argc, char **argv) {
    carter_engine_config config;
    memset(&config, 0, sizeof config);
    config.heap_bytes = 16u * 1024 * 1024;
    int i = 1;
    for (; i < argc && argv[i][0] == '-' && argv[i][1] == '-'; i++) {
        if (strcmp(argv[i], "--heap") == 0 && i + 1 < argc) {
            config.heap_bytes = size_arg(argv[++i]);
        } else if (strcmp(argv[i], "--steps") == 0 && i + 1 < argc) {
            config.turn_steps = atol(argv[++i]);
        } else if (strcmp(argv[i], "--files") == 0 && i + 1 < argc) {
            char *dir = strdup(argv[++i]);
            char *prefix = strchr(dir, '=');
            if (prefix) {
                *prefix++ = 0;
            }
            add_files(dir, prefix ? prefix : "");
        } else if (strcmp(argv[i], "--dev") == 0) {
            config.files_first = 1;
        } else if (strcmp(argv[i], "--plain") == 0) {
            plain = 1;
        } else {
            fprintf(stderr, "carter-engine: unknown option %s\n", argv[i]);
            return 2;
        }
    }
    if (argc - i != 3) {
        fprintf(stderr, "usage: carter-engine [--heap 16M] [--steps N] [--files DIR[=PREFIX]]... "
            "[--dev] [--plain] VOCABULARY|- SCRIPT OPTIONS\n");
        return 2;
    }
    if (strcmp(argv[i], "-") != 0) {
        config.vocabulary = slurp(argv[i], &config.vocabulary_len);
    }
    config.source = slurp(argv[i + 1], &config.source_len);
    config.options = slurp(argv[i + 2], &config.options_len);
    config.files = files;
    config.n_files = n_files;
    config.out = out;
    carter_engine *engine = carter_engine_start(&config);
    if (!engine) {
        fprintf(stderr, "carter-engine: could not start\n");
        return 4;
    }
    char *line = NULL;
    size_t cap = 0;
    ssize_t n;
    while ((n = getline(&line, &cap, stdin)) > 0) {
        if (line[n - 1] == '\n') {
            n--;
        }
        if (n > 0) {
            carter_engine_post(engine, line, (size_t)n);
        }
    }
    static const char stop[] = "{\"t\":\"stop\"}";
    carter_engine_post(engine, stop, sizeof stop - 1);
    carter_engine_free(engine);      // `out` ends the process when the engine has ended
    return 0;
}
