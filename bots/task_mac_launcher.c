/* The Mac task runner's launcher (bots/install_task_mac.sh compiles it to <master folder>/.claude/task-mac/ClaudeEmailTasks
 * and makes it the program the launchd job starts). It starts the command it is given, waits and returns its exit code.
 *
 * Why it exists (measured 2026-12-20, macOS 15.3): macOS decides file permissions (Documents, Downloads) per "responsible
 * process". A launchd job's program is responsible for itself and its children inherit that, EXCEPT when the program is one
 * of Apple's own (Apple's Python.app, as in the Granola job): then every non-Apple program it starts, Claude Code included,
 * becomes responsible for itself. Claude Code is identified by its file path, which changes with every update, so macOS
 * would ask its "would like to access files in your Documents folder" question again after each update, and a task waits
 * on that dialog until someone clicks. With this small program as the job's parent, Apple's Python, Claude Code and all they
 * run are judged as "ClaudeEmailTasks": one fixed path, asked once.
 *
 * Do not rebuild it without need: a different binary is a different program to macOS, which then asks again.
 */
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <sys/wait.h>

extern char **environ;

static pid_t child = 0;

static void pass_on(int sig) {
    if (child > 0) kill(child, sig);
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s program [arguments]\n", argv[0]);
        return 64;
    }
    signal(SIGTERM, pass_on);
    signal(SIGINT, pass_on);
    int rc = posix_spawn(&child, argv[1], NULL, NULL, argv + 1, environ);
    if (rc != 0) {
        fprintf(stderr, "%s: cannot start %s (error %d)\n", argv[0], argv[1], rc);
        return 71;
    }
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) return 71;
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
