#include <windows.h>
#include <stdio.h>

static int fail = 0;

static void need_dll(const char *dll)
{
    HMODULE module = LoadLibraryA(dll);
    if (!module) {
        printf("MISSING %s gle=%lu\n", dll, (unsigned long)GetLastError());
        fail = 1;
        return;
    }
    printf("OK %s\n", dll);
}

static void need_export(const char *dll, const char *fn)
{
    HMODULE module = LoadLibraryA(dll);
    FARPROC proc;
    if (!module) {
        printf("MISSING %s gle=%lu\n", dll, (unsigned long)GetLastError());
        fail = 1;
        return;
    }
    proc = GetProcAddress(module, fn);
    if (!proc) {
        printf("NOEXPORT %s!%s\n", dll, fn);
        fail = 1;
        return;
    }
    printf("OK %s!%s -> %p\n", dll, fn, (void *)proc);
}

static void load_sixm(const char *name, const char *export_name)
{
    HMODULE module = LoadLibraryA(name);
    FARPROC proc;
    if (!module) {
        printf("LOADFAIL %s gle=%lu\n", name, (unsigned long)GetLastError());
        fail = 1;
        return;
    }
    proc = GetProcAddress(module, export_name);
    if (!proc) {
        printf("LOADED %s but missing %s\n", name, export_name);
        fail = 1;
        return;
    }
    printf("LOADED %s %s -> %p\n", name, export_name, (void *)proc);
}

int main(void)
{
    printf("probe start\n");
    need_export("d3d12.dll", "D3D12CreateDevice");
    need_export("d3d12.dll", "D3D12SerializeRootSignature");
    need_dll("dxgi.dll");
    need_export("dxgi.dll", "CreateDXGIFactory2");
    need_dll("bcryptprimitives.dll");
    load_sixm("sixm_host.dll", "larp_mod_main");
    load_sixm("sixm.dll", "larp_mod_main");
    printf(fail ? "probe failed\n" : "probe passed\n");
    return fail;
}
