"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "@/hooks/use-toast";

export default function Home() {
  const [isLogin, setIsLogin] = useState(true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const router = useRouter();

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();

    if (!isLogin && password !== confirmPassword) {
      toast({
        variant: "destructive",
        title: "Error",
        description: "Passwords do not match.",
      });
      return;
    }

    // Simulate authentication
    if (isLogin) {
      toast({
        title: "Login Successful",
        description: `Welcome back ${email}!`,
      });
      router.push("/dashboard");
    } else {
      toast({
        title: "Sign Up Successful",
        description: "Please log in with your new credentials.",
      });
      setIsLogin(true);
    }
  };

  return (
    // <main> because this route is nothing but this card: without a main landmark none of the
    // login page's content sits inside one, so there is nothing for a screen reader to skip to.
    <main className="flex min-h-screen items-center justify-center bg-background">
      <Card className="w-full max-w-md space-y-4">
        <CardHeader className="space-y-2">
          <CardTitle asChild>
            <h1>{isLogin ? "Login" : "Sign Up"}</h1>
          </CardTitle>
          <CardDescription>Enter your credentials to access WicketWise.</CardDescription>
        </CardHeader>
        <CardContent>
          {/* Every control carries an id paired with a <Label htmlFor>, sr-only because the
              design is placeholder-only. A placeholder is not an accessible name (fe-8). */}
          <form onSubmit={handleSubmit} className="space-y-4">
            {!isLogin ? (
              <div>
                <Label htmlFor="full-name" className="sr-only">
                  Full Name
                </Label>
                <Input
                  id="full-name"
                  type="text"
                  autoComplete="name"
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
            ) : null}
            <div>
              <Label htmlFor="email" className="sr-only">
                Email/Username
              </Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="Email/Username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <Label htmlFor="password" className="sr-only">
                Password
              </Label>
              <Input
                id="password"
                type="password"
                autoComplete={isLogin ? "current-password" : "new-password"}
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            {!isLogin ? (
              <div>
                <Label htmlFor="confirm-password" className="sr-only">
                  Confirm Password
                </Label>
                <Input
                  id="confirm-password"
                  type="password"
                  autoComplete="new-password"
                  placeholder="Confirm Password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
            ) : null}
            <Button type="submit" className="w-full">
              {isLogin ? "Login" : "Sign Up"}
            </Button>
          </form>
          <div className="text-sm text-muted-foreground">
            {isLogin ? (
              <>
                Don&apos;t have an account?{" "}
                <Button variant="link" onClick={() => setIsLogin(false)}>
                  Sign Up
                </Button>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <Button variant="link" onClick={() => setIsLogin(true)}>
                  Login
                </Button>
              </>
            )}
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
